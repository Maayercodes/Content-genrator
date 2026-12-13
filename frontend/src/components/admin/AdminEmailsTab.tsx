'use client'

import { useState, useEffect } from 'react'
import {
  Mail,
  Search,
  RefreshCw,
  ExternalLink,
  Smartphone,
  Monitor,
  X,
  Check,
  Copy,
  AlertCircle,
  Send,
  RotateCcw,
  CheckCircle2,
  Loader2
} from 'lucide-react'
import {
  getAdminCapturedEmails,
  getAdminCapturedEmailDetail,
  adminSendCustomEmail,
  adminRetryEmail
} from '@/lib/api'
import { toast } from 'react-hot-toast'
import { motion, AnimatePresence } from 'framer-motion'

interface EmailLogItem {
  id: string
  recipient: string
  subject: string
  template: string
  status: string
  provider: string
  error?: string | null
  external_id?: string | null
  user_id: string | null
  created_at: string
  links_count: number
}

interface EmailDetail {
  id: string
  recipient: string
  subject: string
  template: string
  status: string
  provider: string
  error?: string | null
  external_id?: string | null
  user_id: string | null
  full_html: string
  plain_text: string | null
  links: Array<{ url: string; text: string }>
  metadata: any
  idempotency_key: string | null
  created_at: string
}

export default function AdminEmailsTab({ onNavigateToSmtp }: { onNavigateToSmtp?: () => void }) {
  const [emails, setEmails] = useState<EmailLogItem[]>([])
  const [totalCount, setTotalCount] = useState(0)
  const [statusCounts, setStatusCounts] = useState({ all: 0, sent: 0, failed: 0, captured: 0 })
  const [activeProvider, setActiveProvider] = useState<'smtp' | 'resend' | 'dev'>('smtp')
  const [providerFromEmail, setProviderFromEmail] = useState<string>('')
  const [providerHost, setProviderHost] = useState<string>('')
  const [loading, setLoading] = useState(false)

  const [recipientFilter, setRecipientFilter] = useState('')
  const [templateFilter, setTemplateFilter] = useState('all')
  const [statusFilter, setStatusFilter] = useState('all')
  const [pageOffset, setPageOffset] = useState(0)
  const pageLimit = 30

  // Selected Email Modal
  const [selectedEmailId, setSelectedEmailId] = useState<string | null>(null)
  const [emailDetail, setEmailDetail] = useState<EmailDetail | null>(null)
  const [loadingDetail, setLoadingDetail] = useState(false)
  const [retryingId, setRetryingId] = useState<string | null>(null)
  const [viewMode, setViewMode] = useState<'desktop' | 'mobile'>('desktop')
  const [activeSubTab, setActiveSubTab] = useState<'html' | 'text' | 'links'>('html')
  const [copiedUrl, setCopiedUrl] = useState<string | null>(null)

  // Compose Email Modal
  const [isComposeOpen, setIsComposeOpen] = useState(false)
  const [composeTo, setComposeTo] = useState('')
  const [composeSubject, setComposeSubject] = useState('')
  const [composeMessage, setComposeMessage] = useState('')
  const [composeActionLabel, setComposeActionLabel] = useState('')
  const [composeActionUrl, setComposeActionUrl] = useState('')
  const [sendingCustom, setSendingCustom] = useState(false)

  const fetchEmails = async (overrideOffset?: number) => {
    setLoading(true)
    const effOffset = overrideOffset !== undefined ? overrideOffset : pageOffset
    try {
      const data = await getAdminCapturedEmails({
        recipient: recipientFilter || undefined,
        template: templateFilter !== 'all' ? templateFilter : undefined,
        status: statusFilter !== 'all' ? statusFilter : undefined,
        limit: pageLimit,
        offset: effOffset
      })
      setEmails(data.items || [])
      setTotalCount(data.total || 0)
      if (data.status_counts) setStatusCounts(data.status_counts)
      if (data.active_provider) setActiveProvider(data.active_provider)
      if (data.from_email) setProviderFromEmail(data.from_email)
      if (data.smtp_host) setProviderHost(data.smtp_host)
    } catch (err: any) {
      toast.error('Failed to load email logs')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    setPageOffset(0)
    fetchEmails(0)
  }, [templateFilter, statusFilter])

  const handleOpenEmail = async (id: string) => {
    setSelectedEmailId(id)
    setLoadingDetail(true)
    setEmailDetail(null)
    setActiveSubTab('html')
    setViewMode('desktop')
    try {
      const detail = await getAdminCapturedEmailDetail(id)
      setEmailDetail(detail)
    } catch (err) {
      toast.error('Failed to load email content')
    } finally {
      setLoadingDetail(false)
    }
  }

  const handleRetryEmail = async (id: string) => {
    setRetryingId(id)
    try {
      const res = await adminRetryEmail(id)
      toast.success(res.message || 'Email delivered successfully!')
      await fetchEmails()
      if (selectedEmailId === id) {
        const detail = await getAdminCapturedEmailDetail(id)
        setEmailDetail(detail)
      }
    } catch (err: any) {
      const errMsg = err.response?.data?.detail || 'Retry delivery failed'
      toast.error(errMsg)
      await fetchEmails()
      if (selectedEmailId === id) {
        const detail = await getAdminCapturedEmailDetail(id).catch(() => null)
        if (detail) setEmailDetail(detail)
      }
    } finally {
      setRetryingId(null)
    }
  }

  const handleSendCompose = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!composeTo.trim() || !composeSubject.trim() || !composeMessage.trim()) {
      toast.error('Recipient, subject, and message are required.')
      return
    }
    setSendingCustom(true)
    try {
      const res = await adminSendCustomEmail({
        recipient: composeTo.trim(),
        subject: composeSubject.trim(),
        message: composeMessage.trim(),
        action_label: composeActionLabel.trim() || undefined,
        action_url: composeActionUrl.trim() || undefined,
      })
      toast.success(res.message || 'Email dispatched!')
      setIsComposeOpen(false)
      setComposeTo('')
      setComposeSubject('')
      setComposeMessage('')
      setComposeActionLabel('')
      setComposeActionUrl('')
      fetchEmails(0)
    } catch (err: any) {
      const errMsg = err.response?.data?.detail || 'Failed to send email'
      toast.error(errMsg)
      // Refresh logs immediately because failed attempts are also recorded accurately!
      fetchEmails(0)
    } finally {
      setSendingCustom(false)
    }
  }

  const handleCopyLink = (url: string) => {
    navigator.clipboard.writeText(url)
    setCopiedUrl(url)
    toast.success('Link copied to clipboard!')
    setTimeout(() => setCopiedUrl(null), 2000)
  }

  const getTemplateBadgeColor = (tmpl: string) => {
    switch (tmpl) {
      case 'verify_email':
        return 'bg-blue-500/15 text-blue-400 border-blue-500/30'
      case 'welcome':
        return 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30'
      case 'approver_invite':
        return 'bg-indigo-500/15 text-indigo-300 border-indigo-500/30'
      case 'custom_admin_email':
        return 'bg-accent/15 text-accent border-accent/30'
      case 'autopilot_checkin':
        return 'bg-purple-500/15 text-purple-400 border-purple-500/30'
      case 'autopilot_post_ready':
        return 'bg-amber-500/15 text-amber-400 border-amber-500/30'
      case 'autopilot_result':
        return 'bg-teal-500/15 text-teal-400 border-teal-500/30'
      case 'reconnect_needed':
      case 'admin_alert':
        return 'bg-rose-500/15 text-rose-300 border-rose-500/30'
      default:
        return 'bg-surface-secondary text-muted border-border'
    }
  }

  const renderStatusBadge = (statusVal: string) => {
    const s = (statusVal || '').toLowerCase()
    if (s === 'sent') {
      return (
        <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-emerald-500/15 text-emerald-400 border border-emerald-500/30 text-[10px] font-extrabold uppercase">
          <CheckCircle2 className="h-3 w-3" />
          <span>Sent</span>
        </span>
      )
    }
    if (s === 'failed') {
      return (
        <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-rose-500/15 text-rose-400 border border-rose-500/30 text-[10px] font-extrabold uppercase">
          <AlertCircle className="h-3 w-3" />
          <span>Failed</span>
        </span>
      )
    }
    return (
      <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-blue-500/15 text-blue-400 border border-blue-500/30 text-[10px] font-bold">
        <span className="h-1.5 w-1.5 rounded-full bg-blue-400" />
        <span>{statusVal}</span>
      </span>
    )
  }

  return (
    <div className="space-y-6">
      {/* ─── LIVE PROVIDER STATUS & COMPOSE HEADER ─── */}
      <div className="p-5 rounded-2xl bg-surface border border-border flex flex-col lg:flex-row lg:items-center justify-between gap-4 shadow-sm">
        <div className="flex items-start gap-3.5">
          <div className={`p-2.5 rounded-xl border shrink-0 ${
            activeProvider === 'dev'
              ? 'bg-blue-500/20 text-blue-400 border-blue-500/30'
              : 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30'
          }`}>
            <Mail className="h-5 w-5" />
          </div>
          <div>
            <h3 className="text-sm font-extrabold text-text flex flex-wrap items-center gap-2">
              <span>Email Activity &amp; Delivery Logs</span>
              <span className={`px-2.5 py-0.5 rounded-full font-extrabold text-[10px] uppercase border ${
                activeProvider === 'dev'
                  ? 'bg-blue-500/20 text-blue-300 border-blue-500/30'
                  : 'bg-emerald-500/20 text-emerald-300 border-emerald-500/30'
              }`}>
                Active Provider: {activeProvider === 'smtp' ? `SMTP (${providerHost || 'Configured'})` : activeProvider === 'resend' ? 'Resend API' : 'Dev Outbox (Capture)'}
              </span>
            </h3>
            <p className="text-xs text-muted mt-1">
              {activeProvider === 'dev'
                ? 'Dev mode is active: emails are captured locally without external delivery. Switch to SMTP or Resend in SMTP Email Config for live delivery.'
                : `Live outgoing delivery via ${activeProvider.toUpperCase()} (${providerFromEmail || 'configured sender'}). Both successful sends and delivery errors are tracked below.`}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          {onNavigateToSmtp && (
            <button
              type="button"
              onClick={onNavigateToSmtp}
              className="px-3.5 py-2 rounded-xl bg-surface-secondary border border-border text-muted hover:text-text text-xs font-bold transition"
            >
              Configure Provider
            </button>
          )}
          <button
            type="button"
            onClick={() => fetchEmails()}
            disabled={loading}
            className="px-3.5 py-2 rounded-xl bg-surface-secondary border border-border text-text hover:bg-surface-hover text-xs font-bold transition flex items-center gap-1.5"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin text-accent' : ''}`} />
            <span>Refresh</span>
          </button>
          <button
            type="button"
            onClick={() => setIsComposeOpen(true)}
            className="px-4 py-2 rounded-xl bg-primary hover:bg-primary-hover text-white text-xs font-extrabold transition flex items-center gap-1.5 shadow-sm"
          >
            <Send className="h-3.5 w-3.5" />
            <span>Send Email</span>
          </button>
        </div>
      </div>

      {/* ─── QUICK STATUS PILLS ─── */}
      <div className="flex items-center gap-2 overflow-x-auto pb-1">
        {[
          { id: 'all', label: 'All Logs', count: statusCounts.all },
          { id: 'sent', label: 'Sent', count: statusCounts.sent, cls: 'bg-emerald-500/20 text-emerald-300' },
          { id: 'failed', label: 'Failed', count: statusCounts.failed, cls: 'bg-rose-500/20 text-rose-300' },
          { id: 'captured (dev)', label: 'Captured (Dev)', count: statusCounts.captured, cls: 'bg-blue-500/20 text-blue-300' },
        ].map(p => {
          const active = statusFilter === p.id
          return (
            <button
              key={p.id}
              type="button"
              onClick={() => setStatusFilter(p.id)}
              className={`px-3.5 py-1.5 rounded-xl text-xs font-bold transition flex items-center gap-2 whitespace-nowrap ${
                active
                  ? 'bg-accent text-black font-extrabold shadow-sm'
                  : 'bg-surface border border-border text-muted hover:text-text'
              }`}
            >
              <span>{p.label}</span>
              <span className={`px-1.5 py-0.5 rounded-full text-[10px] font-black ${
                active ? 'bg-black/20 text-black' : (p.cls || 'bg-surface-secondary text-muted')
              }`}>
                {p.count}
              </span>
            </button>
          )
        })}
      </div>

      {/* ─── FILTERS BAR ─── */}
      <div className="p-4 rounded-2xl bg-surface border border-border flex flex-col sm:flex-row items-center justify-between gap-3 shadow-sm">
        <div className="relative flex-1 w-full sm:w-auto">
          <Search className="h-4 w-4 text-muted absolute left-3.5 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            placeholder="Search by recipient email..."
            value={recipientFilter}
            onChange={(e) => setRecipientFilter(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                setPageOffset(0)
                fetchEmails(0)
              }
            }}
            className="w-full pl-10 pr-4 py-2 bg-surface-secondary border border-border rounded-xl text-xs text-text focus:outline-none focus:border-primary"
          />
        </div>

        <div className="flex items-center gap-2 w-full sm:w-auto">
          <select
            value={templateFilter}
            onChange={(e) => setTemplateFilter(e.target.value)}
            className="px-3 py-2 bg-surface-secondary border border-border rounded-xl text-xs font-bold text-text focus:outline-none"
          >
            <option value="all">All Templates</option>
            <option value="custom_admin_email">custom_admin_email</option>
            <option value="admin_alert">admin_alert</option>
            <option value="verify_email">verify_email</option>
            <option value="welcome">welcome</option>
            <option value="approver_invite">approver_invite</option>
            <option value="payment_submitted_user">payment_submitted_user</option>
            <option value="payment_submitted_admin">payment_submitted_admin</option>
            <option value="payment_approved_user">payment_approved_user</option>
            <option value="payment_rejected_user">payment_rejected_user</option>
            <option value="password_reset">password_reset</option>
            <option value="reconnect_needed">reconnect_needed</option>
            <option value="autopilot_checkin">autopilot_checkin</option>
            <option value="autopilot_post_ready">autopilot_post_ready</option>
            <option value="autopilot_result">autopilot_result</option>
          </select>

          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="px-3 py-2 bg-surface-secondary border border-border rounded-xl text-xs font-bold text-text focus:outline-none"
          >
            <option value="all">All Statuses</option>
            <option value="sent">Sent</option>
            <option value="failed">Failed</option>
            <option value="captured (dev)">Captured (Dev)</option>
          </select>
        </div>
      </div>

      {/* ─── EMAILS LIST / TABLE ─── */}
      <div className="rounded-2xl bg-surface border border-border overflow-hidden shadow-sm">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-surface-secondary/70 border-b border-border text-[11px] font-extrabold uppercase text-muted tracking-wider">
              <tr>
                <th className="py-3.5 px-4">Recipient</th>
                <th className="py-3.5 px-4">Subject &amp; Diagnostics</th>
                <th className="py-3.5 px-4">Template</th>
                <th className="py-3.5 px-4">Provider</th>
                <th className="py-3.5 px-4">Status</th>
                <th className="py-3.5 px-4">Timestamp</th>
                <th className="py-3.5 px-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border/60 text-text">
              {loading && emails.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-12 text-center text-muted">
                    <RefreshCw className="h-5 w-5 animate-spin mx-auto mb-2 text-accent" />
                    <span>Loading email logs...</span>
                  </td>
                </tr>
              ) : emails.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-12 text-center text-muted">
                    <Mail className="h-8 w-8 mx-auto mb-2 opacity-30" />
                    <p className="font-semibold text-text">No matching email logs found</p>
                    <p className="text-xs text-muted mt-0.5">
                      Sent, failed, and captured transactional emails appear here automatically.
                    </p>
                  </td>
                </tr>
              ) : (
                emails.map((item) => (
                  <tr key={item.id} className="hover:bg-surface-secondary/40 transition">
                    <td className="py-3 px-4 font-semibold text-text">
                      {item.recipient}
                    </td>
                    <td className="py-3 px-4 max-w-[300px]">
                      <div className="truncate text-text font-medium" title={item.subject}>
                        {item.subject}
                      </div>
                      {item.error && (
                        <div className="text-[10px] text-rose-400 font-mono truncate mt-0.5" title={item.error}>
                          Error: {item.error}
                        </div>
                      )}
                    </td>
                    <td className="py-3 px-4">
                      <span className={`px-2 py-0.5 rounded-full border text-[10px] font-mono font-bold ${getTemplateBadgeColor(item.template)}`}>
                        {item.template}
                      </span>
                    </td>
                    <td className="py-3 px-4 uppercase font-mono text-[10px] text-muted font-bold">
                      {item.provider || 'smtp'}
                    </td>
                    <td className="py-3 px-4">
                      {renderStatusBadge(item.status)}
                    </td>
                    <td className="py-3 px-4 text-muted font-mono text-[11px] whitespace-nowrap">
                      {item.created_at ? new Date(item.created_at).toLocaleString() : ''}
                    </td>
                    <td className="py-3 px-4 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        {(item.status === 'failed' || item.status === 'captured (dev)') && (
                          <button
                            type="button"
                            onClick={() => handleRetryEmail(item.id)}
                            disabled={retryingId === item.id}
                            className="px-2.5 py-1 rounded-lg bg-surface-secondary hover:bg-surface-hover border border-border text-text text-[11px] font-bold transition inline-flex items-center gap-1 disabled:opacity-50"
                            title="Retry sending via active email provider"
                          >
                            <RotateCcw className={`h-3 w-3 ${retryingId === item.id ? 'animate-spin' : ''}`} />
                            <span>Retry</span>
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => handleOpenEmail(item.id)}
                          className="px-3 py-1 rounded-lg bg-primary hover:bg-primary-hover text-white text-[11px] font-bold transition shadow-xs"
                        >
                          View
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {totalCount > pageLimit && (
          <div className="px-4 py-3 border-t border-border bg-surface-secondary/30 flex items-center justify-between text-xs text-muted">
            <span>
              Showing {Math.min(totalCount, pageOffset + 1)}–{Math.min(totalCount, pageOffset + emails.length)} of {totalCount}
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={pageOffset === 0}
                onClick={() => {
                  const next = Math.max(0, pageOffset - pageLimit)
                  setPageOffset(next)
                  fetchEmails(next)
                }}
                className="px-3 py-1 rounded-lg bg-surface border border-border text-text font-bold disabled:opacity-40"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={pageOffset + pageLimit >= totalCount}
                onClick={() => {
                  const next = pageOffset + pageLimit
                  setPageOffset(next)
                  fetchEmails(next)
                }}
                className="px-3 py-1 rounded-lg bg-surface border border-border text-text font-bold disabled:opacity-40"
              >
                Next
              </button>
            </div>
          </div>
        )}
      </div>

      {/* ─── COMPOSE / SEND EMAIL MODAL ─── */}
      <AnimatePresence>
        {isComposeOpen && (
          <div className="fixed inset-0 bg-black/75 backdrop-blur-sm z-50 flex items-center justify-center p-4">
            <motion.div
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.95 }}
              className="bg-surface border border-border rounded-3xl w-full max-w-lg p-6 shadow-2xl space-y-4"
            >
              <div className="flex items-center justify-between border-b border-border pb-3">
                <div>
                  <h3 className="text-base font-black text-text flex items-center gap-2">
                    <Send className="h-4 w-4 text-primary" />
                    <span>Compose &amp; Send Email</span>
                  </h3>
                  <p className="text-[11px] text-muted mt-0.5">
                    Dispatches via active provider ({activeProvider.toUpperCase()}) using the branded Brandflux template.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setIsComposeOpen(false)}
                  className="p-1.5 rounded-xl text-muted hover:text-text"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>

              <form onSubmit={handleSendCompose} autoComplete="off" className="space-y-3.5 text-xs">
                <div>
                  <label className="font-bold text-muted block mb-1">Recipient Email *</label>
                  <input
                    type="email"
                    required
                    value={composeTo}
                    onChange={e => setComposeTo(e.target.value)}
                    placeholder="customer@company.com"
                    className="w-full px-3.5 py-2 rounded-xl bg-surface-secondary border border-border text-text focus:outline-none focus:border-primary"
                  />
                </div>

                <div>
                  <label className="font-bold text-muted block mb-1">Subject *</label>
                  <input
                    type="text"
                    required
                    value={composeSubject}
                    onChange={e => setComposeSubject(e.target.value)}
                    placeholder="Important update regarding your Brandflux workspace"
                    className="w-full px-3.5 py-2 rounded-xl bg-surface-secondary border border-border text-text focus:outline-none focus:border-primary"
                  />
                </div>

                <div>
                  <label className="font-bold text-muted block mb-1">Message *</label>
                  <textarea
                    rows={5}
                    required
                    value={composeMessage}
                    onChange={e => setComposeMessage(e.target.value)}
                    placeholder="Write your message here..."
                    className="w-full px-3.5 py-2 rounded-xl bg-surface-secondary border border-border text-text leading-relaxed focus:outline-none focus:border-primary resize-y"
                  />
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  <div>
                    <label className="font-bold text-muted block mb-1">Button Label (Optional)</label>
                    <input
                      type="text"
                      value={composeActionLabel}
                      onChange={e => setComposeActionLabel(e.target.value)}
                      placeholder="e.g. Open Dashboard"
                      className="w-full px-3 py-2 rounded-xl bg-surface-secondary border border-border text-text"
                    />
                  </div>
                  <div>
                    <label className="font-bold text-muted block mb-1">Button URL (Optional)</label>
                    <input
                      type="url"
                      value={composeActionUrl}
                      onChange={e => setComposeActionUrl(e.target.value)}
                      placeholder="https://brandflux.tntinnov.com/dashboard"
                      className="w-full px-3 py-2 rounded-xl bg-surface-secondary border border-border text-text"
                    />
                  </div>
                </div>

                <div className="flex justify-end gap-2 pt-2 border-t border-border">
                  <button
                    type="button"
                    onClick={() => setIsComposeOpen(false)}
                    className="px-4 py-2 rounded-xl bg-surface-secondary border border-border text-muted hover:text-text font-bold"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={sendingCustom}
                    className="px-5 py-2 rounded-xl bg-primary hover:bg-primary-hover text-white font-extrabold flex items-center gap-1.5 disabled:opacity-50"
                  >
                    {sendingCustom ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Send className="h-3.5 w-3.5" />}
                    <span>{sendingCustom ? 'Sending...' : 'Send Now'}</span>
                  </button>
                </div>
              </form>
            </motion.div>
          </div>
        )}
      </AnimatePresence>

      {/* ─── EMAIL VIEWER MODAL ─── */}
      <AnimatePresence>
        {selectedEmailId && (
          <div className="fixed inset-0 bg-black/80 backdrop-blur-sm z-50 flex items-center justify-center p-3 sm:p-6 overflow-y-auto">
            <motion.div
              initial={{ opacity: 0, scale: 0.95, y: 10 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.95, y: 10 }}
              transition={{ duration: 0.2 }}
              className="bg-surface border border-border rounded-3xl w-full max-w-4xl max-h-[92vh] flex flex-col shadow-2xl overflow-hidden"
            >
              {/* Modal Top Header */}
              <div className="p-4 sm:p-5 border-b border-border bg-surface-secondary/60 flex flex-wrap items-center justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="px-2 py-0.5 rounded-full bg-blue-500/15 text-blue-400 border border-blue-500/30 text-[10px] font-mono font-bold">
                      {emailDetail?.template || 'Email Preview'}
                    </span>
                    {emailDetail?.status && renderStatusBadge(emailDetail.status)}
                    <span className="text-[10px] text-muted font-mono uppercase">
                      via {emailDetail?.provider || 'smtp'}
                    </span>
                  </div>
                  <h3 className="text-base font-bold text-text mt-1 truncate max-w-xl">
                    {emailDetail?.subject || 'Loading email...'}
                  </h3>
                </div>

                <div className="flex items-center gap-2">
                  {(emailDetail?.status === 'failed' || emailDetail?.status === 'captured (dev)') && (
                    <button
                      type="button"
                      onClick={() => emailDetail && handleRetryEmail(emailDetail.id)}
                      disabled={retryingId === emailDetail?.id}
                      className="px-3 py-1.5 rounded-xl bg-accent hover:bg-accent-hover text-black text-xs font-extrabold flex items-center gap-1.5 transition"
                    >
                      <RotateCcw className={`h-3.5 w-3.5 ${retryingId === emailDetail?.id ? 'animate-spin' : ''}`} />
                      <span>Retry Delivery</span>
                    </button>
                  )}

                  {/* Desktop / Mobile Toggle */}
                  <div className="flex items-center bg-surface border border-border rounded-xl p-1 text-xs">
                    <button
                      onClick={() => setViewMode('desktop')}
                      className={`px-2.5 py-1 rounded-lg font-bold flex items-center gap-1.5 transition ${
                        viewMode === 'desktop'
                          ? 'bg-primary text-white shadow-xs'
                          : 'text-muted hover:text-text'
                      }`}
                    >
                      <Monitor className="h-3.5 w-3.5" />
                      <span>Desktop</span>
                    </button>
                    <button
                      onClick={() => setViewMode('mobile')}
                      className={`px-2.5 py-1 rounded-lg font-bold flex items-center gap-1.5 transition ${
                        viewMode === 'mobile'
                          ? 'bg-primary text-white shadow-xs'
                          : 'text-muted hover:text-text'
                      }`}
                    >
                      <Smartphone className="h-3.5 w-3.5" />
                      <span>Mobile</span>
                    </button>
                  </div>

                  <button
                    onClick={() => setSelectedEmailId(null)}
                    className="p-1.5 rounded-xl text-muted hover:text-text hover:bg-surface-secondary transition"
                  >
                    <X className="h-5 w-5" />
                  </button>
                </div>
              </div>

              {/* Delivery Error Banner inside Modal */}
              {emailDetail?.error && (
                <div className="px-5 py-3 bg-rose-500/10 border-b border-rose-500/30 text-xs text-rose-300 flex items-start gap-2">
                  <AlertCircle className="h-4 w-4 shrink-0 mt-0.5 text-rose-400" />
                  <div>
                    <strong className="font-bold">Delivery Error: </strong>
                    <span className="font-mono text-[11px]">{emailDetail.error}</span>
                  </div>
                </div>
              )}

              {/* Sub-Tabs: Rendered HTML | Plain Text | Clickable Links */}
              <div className="px-5 py-2.5 border-b border-border bg-bg/40 flex items-center justify-between text-xs">
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => setActiveSubTab('html')}
                    className={`px-3 py-1.5 rounded-xl font-bold transition ${
                      activeSubTab === 'html'
                        ? 'bg-surface text-text border border-border shadow-xs'
                        : 'text-muted hover:text-text'
                    }`}
                  >
                    Rendered Email
                  </button>
                  <button
                    onClick={() => setActiveSubTab('links')}
                    className={`px-3 py-1.5 rounded-xl font-bold transition flex items-center gap-1.5 ${
                      activeSubTab === 'links'
                        ? 'bg-surface text-text border border-border shadow-xs'
                        : 'text-muted hover:text-text'
                    }`}
                  >
                    <span>Clickable Links</span>
                    <span className="px-1.5 py-0.2 rounded-full bg-surface-secondary text-accent text-[10px] font-bold">
                      {emailDetail?.links?.length || 0}
                    </span>
                  </button>
                  <button
                    onClick={() => setActiveSubTab('text')}
                    className={`px-3 py-1.5 rounded-xl font-bold transition ${
                      activeSubTab === 'text'
                        ? 'bg-surface text-text border border-border shadow-xs'
                        : 'text-muted hover:text-text'
                    }`}
                  >
                    Plain Text
                  </button>
                </div>

                <div className="text-[11px] text-muted truncate max-w-xs">
                  To: <span className="text-text font-semibold">{emailDetail?.recipient}</span>
                </div>
              </div>

              {/* Modal Body */}
              <div className="flex-1 overflow-y-auto p-4 sm:p-6 bg-bg flex justify-center">
                {loadingDetail ? (
                  <div className="py-20 text-center text-muted">
                    <RefreshCw className="h-6 w-6 animate-spin mx-auto mb-2 text-accent" />
                    <span>Loading rendered template...</span>
                  </div>
                ) : activeSubTab === 'html' ? (
                  <div
                    className={`transition-all duration-200 border border-border/80 rounded-2xl shadow-xl overflow-hidden bg-bg ${
                      viewMode === 'mobile' ? 'w-[375px]' : 'w-[640px]'
                    }`}
                  >
                    <iframe
                      title="Rendered Email Preview"
                      srcDoc={emailDetail?.full_html || ''}
                      className="w-full h-[560px] bg-transparent border-0"
                      sandbox="allow-popups allow-popups-to-escape-sandbox allow-same-origin allow-scripts"
                    />
                  </div>
                ) : activeSubTab === 'links' ? (
                  <div className="w-full max-w-2xl space-y-3">
                    <p className="text-xs text-muted mb-2">
                      Action links extracted from this email:
                    </p>
                    {(!emailDetail?.links || emailDetail.links.length === 0) ? (
                      <div className="p-8 text-center text-muted border border-border rounded-xl">
                        No links found in this email.
                      </div>
                    ) : (
                      emailDetail.links.map((link, idx) => (
                        <div
                          key={idx}
                          className="p-3.5 rounded-xl bg-surface border border-border flex items-center justify-between gap-3 shadow-xs"
                        >
                          <div className="min-w-0 flex-1">
                            <span className="text-xs font-bold text-text block">
                              {link.text || 'Action Link'}
                            </span>
                            <span className="text-[11px] font-mono text-muted truncate block mt-0.5" title={link.url}>
                              {link.url}
                            </span>
                          </div>

                          <div className="flex items-center gap-2 shrink-0">
                            <button
                              onClick={() => handleCopyLink(link.url)}
                              className="p-2 rounded-lg bg-surface-secondary border border-border text-muted hover:text-text transition"
                              title="Copy URL"
                            >
                              {copiedUrl === link.url ? <Check className="h-3.5 w-3.5 text-success" /> : <Copy className="h-3.5 w-3.5" />}
                            </button>
                            <a
                              href={link.url}
                              target="_blank"
                              rel="noreferrer"
                              className="px-3 py-1.5 rounded-lg bg-primary hover:bg-primary-hover text-white text-xs font-bold transition flex items-center gap-1.5"
                            >
                              <span>Open</span>
                              <ExternalLink className="h-3.5 w-3.5" />
                            </a>
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                ) : (
                  <div className="w-full max-w-2xl">
                    <pre className="p-4 rounded-xl bg-surface border border-border font-mono text-xs text-text whitespace-pre-wrap leading-relaxed">
                      {emailDetail?.plain_text || 'No plain text version provided.'}
                    </pre>
                  </div>
                )}
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>
    </div>
  )
}
