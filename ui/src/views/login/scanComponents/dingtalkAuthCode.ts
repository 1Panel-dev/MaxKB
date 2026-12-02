export const createAuthCodeHandler = (
  loginWithDingTalk: (authCode: string) => Promise<boolean>,
  onLoginSuccess: () => unknown,
) => {
  const processedAuthCodes = new Set<string>()

  return async (authCode: string) => {
    if (processedAuthCodes.has(authCode)) return
    processedAuthCodes.add(authCode)
    if (await loginWithDingTalk(authCode)) {
      await onLoginSuccess()
    }
  }
}
