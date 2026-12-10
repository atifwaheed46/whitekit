import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, formatTime, label, money } from './api'

afterEach(() => vi.unstubAllGlobals())

describe('API client', () => {
  it('includes CSRF for a mutation and preserves multipart boundaries', async () => {
    const upload = new FormData()
    upload.append('description', 'Review notes')
    const fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify({ id: 'record' }), { status: 201 }))
    vi.stubGlobal('fetch', fetch)
    await expect(
      api('/findings/example/evidence', { method: 'POST', csrf: 'secret', data: upload }),
    ).resolves.toEqual({ id: 'record' })
    expect(fetch).toHaveBeenCalledWith('/api/findings/example/evidence', {
      method: 'POST',
      headers: { 'X-CSRF-Token': 'secret' },
      body: upload,
    })
  })

  it('shows field-specific API errors', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            detail: [{ field: 'body.expires_at', message: 'A current expiry is required' }],
          }),
          { status: 422 },
        ),
      ),
    )
    await expect(api('/authorizations')).rejects.toThrow('expires_at · A current expiry is required')
  })
})

describe('record formatting', () => {
  it('honors currency precision and unavailable values', () => {
    expect(money(12500, 'USD')).toBe('$125.00')
    expect(money(12500, 'JPY')).toBe('¥12,500')
    expect(formatTime()).toBe('—')
    expect(label('pending_review')).toBe('Pending review')
  })
})
