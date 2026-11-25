import argparse
from collections import Counter
from functools import cache
import importlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys

from tree_sitter import Language, Parser


ROOT = Path(__file__).resolve().parents[1]
INCLUDE = ('',)
EXCLUDE = (
    'dist/**',
    'src/api/schema.gen.ts',
    'src/envd/schema.gen.ts',
    'src/envd/**/*_pb.ts',
    'src/envd/**/*_connect.ts',
    'src/sandbox/mcp.d.ts',
    '**/vendor/**',
    '**/third_party/**',
    '**/node_modules/**',
    '**/dist/**',
    '**/fixtures/**',
    '**/Fixtures/**',
    '**/generated/**',
    '**/Generated/**',
    '**/*.generated.*',
    '**/*.gen.*',
    '**/*.min.*',
)
DOCUMENTED = (
    'src/**/*.ts',
    'src/*.ts',
)
GRAMMARS = {
    '.ts': 'typescript', '.mts': 'typescript', '.cts': 'typescript', '.tsx': 'tsx',
    '.js': 'javascript', '.mjs': 'javascript', '.cjs': 'javascript', '.jsx': 'javascript',
    '.rs': 'rust', '.swift': 'swift', '.kt': 'kotlin', '.kts': 'kotlin',
    '.py': 'python', '.pyi': 'python', '.sh': 'bash', '.bash': 'bash',
    '.css': 'css', '.html': 'html', '.sql': 'sql', '.c': 'c', '.h': 'c',
    '.cpp': 'cpp', '.hpp': 'cpp', '.go': 'go',
}
COMMENT_NODES = {'comment', 'line_comment', 'block_comment', 'multiline_comment', 'marginalia'}
KEEP = re.compile(rb'^(?://+!?|#|--|/\*+!?|<!--)[ \t]*keep:[ \t]+\S')
TOOL_COMMENT = re.compile(
    rb'^(?:#!|<!--(?:\[if |#(?:include|echo|set)\b)|///[ \t]*<(?:reference|amd-module|amd-dependency)\b|'
    rb'(?://|#|--|/\*+|<!--)[ \t]*(?:'
    rb'(?:SPDX-License-Identifier:|Copyright\b|@(?:license|preserve)\b)|'
    rb'(?:@ts-(?:check|nocheck|ignore|expect-error)\b|eslint(?:-\w+)*\b|prettier-ignore\b|'
    rb'biome-ignore\b|oxlint-(?:disable|enable)(?:-\w+)*\b|istanbul ignore\b|c8 ignore\b|v8 ignore\b|'
    rb'sourceMappingURL=|sourceURL=|[#@][ \t]*(?:__PURE__|__NO_SIDE_EFFECTS__)\b|'
    rb'@(?:vite-ignore|webpackIgnore|webpackChunkName|webpackMode|webpackPrefetch|webpackPreload)\b|'
    rb'swift(?:lint|format):|ktlint-|noinspection\b|region\b(?= .*fold)|'
    rb'(?:ruff|fmt|isort|type|pyright|mypy|pylint|pyre|pytype|yapf|spellchecker|cspell):|'
    rb'shellcheck[ \t]+(?:disable|enable|source|shell|external-sources)=|noqa\b|\w+-coding[:=]|.*?coding[:=][ \t]*[-\w.]+[ \t]*$|'
    rb'statement-breakpoint\b|sqlfluff:|liquibase\b|changeset\b|rollback\b|\+ (?:goose|migrate)\b|'
    rb'go:|\+build\b|NOLINT\b|clang-format\b|IWYU pragma:)))'
)


def git(*args):
    return subprocess.check_output(('git', *args), cwd=ROOT)


def matches(path, patterns):
    return any(path.full_match(pattern) for pattern in patterns)


def in_scope(name):
    path = PurePosixPath(name)
    return (
        path.suffix in GRAMMARS
        and any(name.startswith(prefix) for prefix in INCLUDE)
        and not matches(path, EXCLUDE)
    )


@cache
def parser_for(name):
    grammar = GRAMMARS[name]
    if grammar in {'typescript', 'tsx'}:
        module = importlib.import_module('tree_sitter_typescript')
        language = getattr(module, f'language_{grammar}')
    else:
        language = importlib.import_module(f'tree_sitter_{grammar}').language
    return Parser(Language(language()))


def comments(node):
    cursor = node.walk()
    while True:
        if cursor.node.type in COMMENT_NODES:
            yield cursor.node
        elif cursor.goto_first_child():
            continue
        while not cursor.goto_next_sibling():
            if not cursor.goto_parent():
                return


def parse(path, data):
    return parser_for(PurePosixPath(path).suffix).parse(data).root_node


def source_comments(path, data):
    for node in comments(parse(path, data)):
        yield node.start_point.row + 1, data[node.start_byte:node.end_byte].strip()


def documented(path, comment):
    if not matches(PurePosixPath(path), DOCUMENTED):
        return False
    return comment.startswith((b'/**', b'/*!', b'//!')) or (comment.startswith(b'///') and not comment.startswith(b'////'))


def changes(base, head):
    entries = iter(git('diff', '--name-status', '-z', '-M', base, *([head] if head else []), '--').split(b'\0'))
    for status in entries:
        if not status:
            break
        old = os.fsdecode(next(entries))
        new = os.fsdecode(next(entries)) if status[:1] in {b'R', b'C'} else old
        if status != b'D':
            yield new, old if status[:1] not in {b'A', b'C'} else None
    if not head:
        for path in git('ls-files', '--others', '--exclude-standard', '-z').split(b'\0'):
            if path:
                yield os.fsdecode(path), None


def committed_source(path, revision):
    mode = git('ls-tree', revision, '--', f':(literal){path}').split(b' ', 1)[0]
    return git('show', f'{revision}:{path}') if mode in {b'100644', b'100755'} else None


def current_source(path, head):
    if head:
        return committed_source(path, head)
    file = ROOT / path
    return file.read_bytes() if file.is_file() and not file.is_symlink() else None


def introduced_comments(base, head):
    for path, old in changes(base, head):
        if not in_scope(path):
            continue
        data = current_source(path, head)
        if data is None:
            continue
        previous = Counter()
        if old and in_scope(old):
            previous.update(text for _, text in source_comments(old, committed_source(old, base) or b''))
        for line, comment in source_comments(path, data):
            if previous[comment]:
                previous[comment] -= 1
            elif KEEP.match(comment):
                yield path, line, True
            elif not TOOL_COMMENT.match(comment) and not documented(path, comment):
                yield path, line, False


def keep_count(head, changed_paths):
    try:
        names = git('grep', '-I', '-l', '-z', '-F', '-e', 'keep:', *([head] if head else []), '--')
    except subprocess.CalledProcessError as error:
        if error.returncode != 1:
            raise
        names = b''
    paths = {os.fsdecode(name.split(b':', 1)[1] if head else name) for name in names.split(b'\0') if name}
    count = 0
    for path in paths | changed_paths:
        if not in_scope(path):
            continue
        data = current_source(path, head)
        if data:
            count += sum(bool(KEEP.match(comment)) for _, comment in source_comments(path, data))
    return count


def main():
    cli = argparse.ArgumentParser(description='Check source comments introduced since a Git revision.')
    cli.add_argument('--base', default='HEAD')
    cli.add_argument('--head', help='Read a Git revision instead of the working tree')
    cli.add_argument('--event', type=Path, help='GitHub pull request event payload')
    args = cli.parse_args()
    base = git('rev-parse', '--verify', f'{args.base}^{{commit}}').decode().strip()
    head = git('rev-parse', '--verify', f'{args.head}^{{commit}}').decode().strip() if args.head else None
    approved = False
    if args.event:
        event = json.loads(args.event.read_bytes())
        approved = any(label['name'] == 'comment-keep-approved' for label in event['pull_request']['labels'])
    failed = False
    keep_paths = set()
    for path, line, is_keep in introduced_comments(base, head):
        if is_keep:
            keep_paths.add(path)
            if approved:
                continue
            message = 'A new keep: comment requires the comment-keep-approved PR label.'
        else:
            message = 'Move new explanation to docs/adr/ or remove the comment.'
        print(f'{path}:{line}: {message}', file=sys.stderr)
        failed = True
    count = keep_count(head, keep_paths)
    if count > 50:
        print(f'Found {count} keep: comments in checked source. The limit is 50.', file=sys.stderr)
        failed = True
    if not failed:
        print('Source comment check passed.')
    return int(failed)


if __name__ == '__main__':
    sys.exit(main())
