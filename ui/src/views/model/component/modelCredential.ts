import type { Dict } from '@/api/type/common'
import type { FormField } from '@/components/dynamics-form/type'

export const isEndpointField = (fieldName: string) => {
  const name = fieldName.toLowerCase()
  return name === 'api_base' || name === 'url' || name.endsWith('_url')
}

const getSecretFields = (fields: Array<FormField>) => {
  return fields.filter((field) => field.input_type === 'PasswordInput')
}

const hasChangedEndpoint = (
  credential: Dict<any>,
  originalCredential: Dict<any>,
  fields: Array<FormField>,
) => {
  return fields.some((field) => {
    if (!isEndpointField(field.field)) {
      return false
    }
    const value = credential[field.field]
    return (
      value !== undefined &&
      value !== null &&
      value !== '' &&
      value !== originalCredential[field.field]
    )
  })
}

export const clearStoredSecretsOnEndpointChange = (
  credential: Dict<any>,
  originalCredential: Dict<any>,
  fields: Array<FormField>,
) => {
  if (!hasChangedEndpoint(credential, originalCredential, fields)) {
    return
  }
  getSecretFields(fields).forEach(({ field }) => {
    if (
      originalCredential[field] !== undefined &&
      credential[field] === originalCredential[field]
    ) {
      credential[field] = ''
    }
  })
}
