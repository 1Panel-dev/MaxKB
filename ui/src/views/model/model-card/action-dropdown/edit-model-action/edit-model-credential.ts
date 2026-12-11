// Prevents a stored masked credential from being submitted to a newly selected endpoint.
const ENDPOINT_FIELD_NAMES = new Set(['base', 'endpoint', 'host', 'url'])
const ENDPOINT_FIELD_SUFFIXES = ['_base', '_endpoint', '_host', '_url']

function isEndpointCredentialField(field: string) {
  const fieldName = field.toLowerCase()
  return (
    ENDPOINT_FIELD_NAMES.has(fieldName) ||
    ENDPOINT_FIELD_SUFFIXES.some((suffix) => fieldName.endsWith(suffix))
  )
}

function getEndpointSignature(credential: Record<string, unknown>) {
  return JSON.stringify(
    Object.keys(credential)
      .filter(isEndpointCredentialField)
      .sort()
      .map((field) => [field, credential[field]]),
  )
}

export function clearMaskedPasswordFieldsOnEndpointChange(
  credential: Record<string, unknown>,
  originalCredential: Record<string, unknown>,
  passwordFields: string[],
) {
  if (getEndpointSignature(credential) === getEndpointSignature(originalCredential)) return

  passwordFields.forEach((field) => {
    if (credential[field] && credential[field] === originalCredential[field]) {
      credential[field] = ''
    }
  })
}
