import type * as React from 'react'
import type { Translate } from './client-types.js'
import {
  BYBIT_CONNECT_PATH,
  BYBIT_OAUTH_ACTION_HEADER,
  BYBIT_OAUTH_ACTION_PATH,
  BYBIT_OAUTH_PANEL_PATH,
  BYBIT_OWNER_LINK_CODE,
} from './bybit-oauth-panel-contract.ts'
import type {
  BybitAuthorizationAction,
  BybitAuthorizationAttempt,
  BybitAuthorizationStatus,
} from './bybit-oauth-panel-contract.ts'

type Environment = 'testnet' | 'live'
type OAuthRuntime = Pick<typeof React, 'createElement' | 'useEffect' | 'useState'>
const attemptUnavailable = new Error('bybit_oauth_attempt_unavailable')
const TOKEN_INPUT_ID = 'bq-bybit-access-token'

async function oauthRequest<T>(query: string, signal?: AbortSignal, action?: BybitAuthorizationAction): Promise<T> {
  const timeout = AbortSignal.timeout(6_000)
  const path =
    action === undefined
      ? `${BYBIT_OAUTH_PANEL_PATH}${query}`
      : action.action === 'link_owner'
        ? BYBIT_OAUTH_ACTION_PATH
        : BYBIT_CONNECT_PATH
  const response = await fetch(path, {
    credentials: 'same-origin',
    cache: 'no-store',
    redirect: 'error',
    signal: signal === undefined ? timeout : AbortSignal.any([signal, timeout]),
    ...(action === undefined
      ? { headers: { accept: 'application/json' } }
      : {
          method: 'POST',
          body: JSON.stringify(action),
          headers: { accept: 'application/json', 'content-type': 'application/json', [BYBIT_OAUTH_ACTION_HEADER]: '1' },
        }),
  })
  if (!response.ok) {
    if ([401, 403, 404].includes(response.status)) throw attemptUnavailable
    throw new Error('bybit_oauth_unavailable')
  }
  return (await response.json()) as T
}

function authorizationLink(value: string, env: Environment): string | null {
  try {
    const target = new URL(value)
    const origin = env === 'testnet' ? 'https://testnet.bybit.com' : 'https://www.bybit.com'
    return target.origin === origin && target.pathname === '/oauth' && !target.username && !target.password
      ? target.href
      : null
  } catch {
    return null
  }
}

export function bybitOAuthSettings(react: OAuthRuntime) {
  const h = react.createElement
  return function BybitOAuthSettings({
    env,
    t,
    onAuthorized,
  }: {
    env: Environment
    t: Translate
    onAuthorized: () => void
  }) {
    const [connected, setConnected] = react.useState<boolean | null>(null)
    const [accountId, setAccountId] = react.useState<string | null>(null)
    const [attempt, setAttempt] = react.useState<BybitAuthorizationAttempt | null>(null)
    const [busy, setBusy] = react.useState(false)
    const [failed, setFailed] = react.useState(false)
    const [linkResult, setLinkResult] = react.useState<'linked' | 'failed' | null>(null)
    const id = attempt?.attempt
    const stage = attempt?.stage
    const authorized = stage === 'authorized'
    const running = stage !== undefined && !['authorized', 'cancelled', 'failed'].includes(stage)

    react.useEffect(() => {
      const controller = new AbortController()
      void oauthRequest<BybitAuthorizationStatus>('', controller.signal)
        .then((status) => {
          if (controller.signal.aborted || typeof status.connected !== 'boolean') return
          setConnected(status.connected)
          setAccountId(
            status.connected && typeof status.accountId === 'string' && /^\d{1,24}$/u.test(status.accountId)
              ? status.accountId
              : null,
          )
        })
        .catch(() => undefined)
      return () => controller.abort()
    }, [env, authorized])

    react.useEffect(() => {
      if (id === undefined) return
      // The host also expires abandoned attempts if the view has already closed.
      return () => {
        void oauthRequest('', undefined, { action: 'cancel', attempt: id }).catch(() => undefined)
      }
    }, [id])

    react.useEffect(() => {
      if (id === undefined || !running || busy) return
      const controller = new AbortController()
      let timer: ReturnType<typeof setTimeout> | undefined
      async function poll() {
        try {
          const update = await oauthRequest<BybitAuthorizationAttempt>(
            `?attempt=${encodeURIComponent(id ?? '')}`,
            controller.signal,
          )
          if (controller.signal.aborted || update.attempt !== id) return
          setAttempt(update)
          if (update.stage === 'authorized') {
            setConnected(true)
            onAuthorized()
          }
          if (['authorized', 'cancelled', 'failed'].includes(update.stage)) return
        } catch (error) {
          if (controller.signal.aborted) return
          if (error === attemptUnavailable) {
            setAttempt(null)
            setFailed(true)
            return
          }
        }
        timer = setTimeout(poll, 850)
      }
      timer = setTimeout(poll, 300)
      return () => {
        controller.abort()
        clearTimeout(timer)
      }
    }, [id, running, busy])

    if (connected === null) return null
    async function send(action: Exclude<BybitAuthorizationAction, { action: 'link_owner' }>) {
      if (busy) return
      setBusy(true)
      setFailed(false)
      setLinkResult(null)
      try {
        const value = await oauthRequest<BybitAuthorizationAttempt>('', undefined, action)
        setAttempt(value)
        if (value.stage === 'authorized') {
          setConnected(true)
          onAuthorized()
        }
      } catch {
        setFailed(true)
      } finally {
        setBusy(false)
      }
    }
    async function linkOwner(event: React.FormEvent<HTMLFormElement>) {
      event.preventDefault()
      if (busy || running) return
      const form = event.currentTarget
      const value = new FormData(form).get('link-code')
      form.reset()
      const code = typeof value === 'string' ? value.trim() : ''
      if (!BYBIT_OWNER_LINK_CODE.test(code)) {
        setLinkResult('failed')
        return
      }
      setBusy(true)
      setLinkResult(null)
      try {
        const result = await oauthRequest<{ linked: boolean }>('', undefined, { action: 'link_owner', code })
        setLinkResult(result.linked === true ? 'linked' : 'failed')
      } catch {
        setLinkResult('failed')
      } finally {
        setBusy(false)
      }
    }

    function manualForm(attemptId: string, kind: 'code' | 'token') {
      const isCode = kind === 'code'
      const id = isCode ? 'bq-bybit-authorization-code' : TOKEN_INPUT_ID
      return h(
        'form',
        {
          key: attemptId + kind,
          method: 'post',
          onSubmit: (event: React.FormEvent<HTMLFormElement>) => {
            event.preventDefault()
            if (busy) return
            const form = event.currentTarget
            const input = form.elements.namedItem(id)
            const value = input && 'value' in input && typeof input.value === 'string' ? input.value.trim() : ''
            form.reset()
            if (value.length === 0) {
              setFailed(true)
              return
            }
            void send(
              isCode
                ? { action: 'submit_code', attempt: attemptId, code: value }
                : { action: 'submit_token', attempt: attemptId, token: value },
            )
          },
        },
        h(
          'label',
          null,
          t(isCode ? 'settingsOAuthCode' : 'settingsOAuthToken'),
          h('input', {
            id,
            type: 'password',
            autoComplete: 'off',
            autoCapitalize: 'none',
            spellCheck: false,
            maxLength: isCode ? 2048 : 4096,
            required: true,
            disabled: busy,
          }),
        ),
        h(
          'button',
          { className: 'bq-button', type: 'submit', disabled: busy },
          t(isCode ? 'settingsOAuthCodeSubmit' : 'settingsOAuthTokenSubmit'),
        ),
      )
    }

    const href =
      attempt?.stage === 'open_browser' || attempt?.stage === 'enter_token' ? authorizationLink(attempt.url, env) : null
    return h(
      'div',
      { className: 'bq-account-table' },
      !running
        ? h(
            'button',
            {
              className: 'bq-button',
              type: 'button',
              disabled: busy,
              onClick: () => void send({ action: 'begin', requestId: globalThis.crypto.randomUUID() }),
            },
            t(connected ? 'settingsOAuthReconnect' : 'settingsOAuthConnect'),
          )
        : null,
      href === null
        ? null
        : h(
            'a',
            { className: 'bq-button', href, target: '_blank', rel: 'noopener noreferrer' },
            t('settingsOAuthOpen'),
          ),
      attempt?.stage === 'enter_token' && href !== null
        ? h(
            'div',
            { key: attempt.attempt },
            h('p', null, t('settingsOAuthManualHelp')),
            manualForm(attempt.attempt, 'code'),
            h(
              'details',
              null,
              h('summary', null, t('settingsOAuthExistingToken')),
              manualForm(attempt.attempt, 'token'),
            ),
          )
        : null,
      attempt?.stage === 'select_account'
        ? h(
            'div',
            null,
            h('p', null, t('settingsOAuthSelect')),
            attempt.accounts.map((account) =>
              h(
                'button',
                {
                  className: 'bq-button',
                  type: 'button',
                  key: account.id,
                  disabled: busy,
                  onClick: () => void send({ action: 'select', attempt: attempt.attempt, id: account.id }),
                },
                account.label,
              ),
            ),
          )
        : null,
      running && id !== undefined
        ? h(
            'button',
            {
              className: 'bq-button',
              type: 'button',
              disabled: busy || stage === 'cancelling',
              onClick: () => void send({ action: 'cancel', attempt: id }),
            },
            t('settingsOAuthCancel'),
          )
        : null,
      failed || stage === 'failed'
        ? h(
            'p',
            { role: 'status' },
            t(
              attempt?.stage === 'failed' && attempt.reason === 'code_exchange'
                ? 'settingsOAuthExchangeFailed'
                : attempt?.stage === 'failed' && attempt.reason === 'account_list'
                  ? 'settingsOAuthListFailed'
                  : 'settingsOAuthFailed',
            ),
          )
        : stage === 'authorized' || (stage === undefined && connected)
          ? h('p', { role: 'status' }, t('settingsOAuthConnected'))
          : stage === 'waiting' || stage === 'authorizing' || stage === 'cancelling'
            ? h('p', { role: 'status' }, t('settingsOAuthWorking'))
            : null,
      connected && accountId !== null && !running
        ? h(
            'details',
            { className: 'bq-account-table' },
            h('summary', null, t(env === 'live' ? 'settingsOAuthLinkMainnetOwner' : 'settingsOAuthLinkOwner')),
            h('p', null, `${t('settingsOAuthSelectedAccount')} · ${accountId}`),
            h('p', null, t(env === 'live' ? 'settingsOAuthLinkMainnetInstructions' : 'settingsOAuthLinkInstructions')),
            h(
              'form',
              { method: 'post', onSubmit: (event: React.FormEvent<HTMLFormElement>) => void linkOwner(event) },
              h(
                'label',
                null,
                t('settingsOAuthLinkCode'),
                h('input', {
                  name: 'link-code',
                  type: 'password',
                  autoComplete: 'off',
                  autoCapitalize: 'none',
                  spellCheck: false,
                  maxLength: 65,
                  required: true,
                  disabled: busy,
                }),
              ),
              h('button', { className: 'bq-button', type: 'submit', disabled: busy }, t('settingsOAuthLinkSubmit')),
            ),
            linkResult === null
              ? null
              : h(
                  'p',
                  { role: 'status' },
                  t(
                    linkResult === 'linked'
                      ? env === 'live'
                        ? 'settingsOAuthMainnetLinked'
                        : 'settingsOAuthLinked'
                      : 'settingsOAuthLinkFailed',
                  ),
                ),
          )
        : null,
    )
  }
}
