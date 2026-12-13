/**
 * Shared media resolution utility for local preview, public R2, and production reverse-proxy routing.
 *
 * All backend-hosted media is routed through the `/api/py/...` proxy prefix, which is the
 * same path used for every API call (proven reachable in production). The bare `/api/media/...`
 * path is NOT reliably proxied by the production web server, which caused broken images.
 */
const MEDIA_PROXY_PREFIX = '/api/py'

export function resolveMediaUrl(url?: string | null): string {
  if (!url || typeof url !== 'string') return ''
  const cleanUrl = url.trim()
  if (!cleanUrl) return ''
  if (cleanUrl.startsWith('data:') || cleanUrl.startsWith('blob:')) return cleanUrl

  // Already routed through the proxy prefix
  if (cleanUrl.includes('/api/py/api/media/')) {
    return cleanUrl.substring(cleanUrl.indexOf('/api/py/api/media/'))
  }
  if (cleanUrl.includes('/api/py/static/')) {
    return cleanUrl.substring(cleanUrl.indexOf('/api/py/static/'))
  }

  // Extract backend media paths so they load same-origin over HTTPS via the proxy
  if (cleanUrl.includes('/api/media/')) {
    return MEDIA_PROXY_PREFIX + cleanUrl.substring(cleanUrl.indexOf('/api/media/'))
  }
  if (cleanUrl.includes('/media/posts/')) {
    return MEDIA_PROXY_PREFIX + '/api' + cleanUrl.substring(cleanUrl.indexOf('/media/posts/'))
  }
  if (cleanUrl.includes('/media/references/')) {
    return MEDIA_PROXY_PREFIX + '/api' + cleanUrl.substring(cleanUrl.indexOf('/media/references/'))
  }
  if (cleanUrl.includes('/static/')) {
    return MEDIA_PROXY_PREFIX + cleanUrl.substring(cleanUrl.indexOf('/static/'))
  }

  if (cleanUrl.startsWith('/')) {
    return cleanUrl
  }

  if (cleanUrl.startsWith('http://') || cleanUrl.startsWith('https://')) {
    return cleanUrl
  }

  return `${MEDIA_PROXY_PREFIX}/api/media/posts/${cleanUrl.replace(/^\/+/, '')}`
}
