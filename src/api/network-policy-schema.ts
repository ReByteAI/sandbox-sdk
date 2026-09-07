// RVM-specific endpoints extend the upstream generated API schema. Keep this
// contract outside schema.gen.ts so upstream regeneration cannot erase it.
export interface RvmNetworkPolicy {
  egress: {
    allowOut?: string[]
    denyOut?: string[]
    allowedDomains?: string[]
    managedDomainSets?: 'package_managers'[]
  }
  allowPublicTraffic: boolean
}

type PolicyResponse = {
  200: { content: { 'application/json': RvmNetworkPolicy } }
  default: { content: { 'application/json': { message: string } } }
}

export interface RvmNetworkPolicyPaths {
  '/sandboxes/{sandboxID}/network-policy': {
    get: {
      parameters: { path: { sandboxID: string } }
      responses: PolicyResponse
    }
    put: {
      parameters: { path: { sandboxID: string } }
      requestBody: { content: { 'application/json': RvmNetworkPolicy } }
      responses: PolicyResponse
    }
  }
}
