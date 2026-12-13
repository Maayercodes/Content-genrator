'use client'

import { useState, useEffect, Suspense, Fragment } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { useSearchParams } from 'next/navigation'
import toast from 'react-hot-toast'
import {
  ShieldAlert,
  Users,
  Activity,
  DollarSign,
  AlertTriangle,
  Search,
  RefreshCw,
  Ban,
  LogOut,
  Trash2,
  Sliders,
  Building2,
  FileText,
  X,
  Check,
  Globe,
  TrendingUp,
  Cpu,
  Layers,
  ShieldCheck,
  Eye,
  EyeOff,
  Sparkles,
  Lock,
  KeyRound,
  Download,
  RotateCcw,
  Radar,
  Radio,
  Power,
  ExternalLink,
  Plus,
  Play,
  ChevronLeft,
  ChevronRight,
  CornerDownRight,
  UserCheck,
  Loader2,
} from 'lucide-react'
import {
  getAdminOverview,
  getAdminUsers,
  getAdminUserDetail,
  adminSuspendUser,
  adminReactivateUser,
  adminChangeUserPlan,
  adminResetUserUsage,
  adminForceLogoutUser,
  adminDeleteUser,
  adminPurgeUser,
  adminAdjustUserLimits,
  adminResetPassword,
  adminRestoreUser,
  adminExportUserData,
  adminDownloadUserPdf,
  getAdminUsageReport,
  getAdminAuditLogs,
  getAdminScans,
  adminTestScan,
  adminRescanUser,
  getAdminFeatureFlags,
  updateAdminFeatureFlags,
  getAdminAICredentials,
  updateAdminAICredentials,
  testAdminAICredentials,
  getAdminPublishingMonitor,
  adminRetryPost,
  getAdminPlans,
  updateAdminPlans,
  getAdminSystemHealth,
  getAdminTeam,
  adminCreateAdmin,
  adminUpdateAdminRole,
  adminUpdateAdminCredentials,
  adminApproveUser,
  adminRejectApproval,
  adminSetNonPayment,
  api
} from '@/lib/api'
import AdminEmailsTab from '@/components/admin/AdminEmailsTab'
import AdminIntegrationsTab from '@/components/admin/AdminIntegrationsTab'
import AdminPaymentApprovalsTab from '@/components/admin/AdminPaymentApprovalsTab'
import AdminBankDetailsTab from '@/components/admin/AdminBankDetailsTab'
import AdminSMTPSettingsTab from '@/components/admin/AdminSMTPSettingsTab'
import AdminCreateUserModal from '@/components/admin/AdminCreateUserModal'
import { SocialIcon } from '@/components/shared/SocialIcons'

type AdminTab = 'overview' | 'approvals' | 'users' | 'bank' | 'smtp' | 'emails' | 'plans' | 'integrations' | 'usage' | 'credentials' | 'audit' | 'health' | 'admins'

function AdminPortalContent() {
  const searchParams = useSearchParams()
  const tabFromUrl = (searchParams.get('tab') as AdminTab) || 'overview'
  const [activeTab, setActiveTab] = useState<AdminTab>(tabFromUrl)
  const [loading, setLoading] = useState(true)
  const [accessDenied, setAccessDenied] = useState(false)

  // Sync tab with URL
  useEffect(() => {
    if (tabFromUrl) {
      setActiveTab(tabFromUrl)
    }
  }, [tabFromUrl])

  // ─── 1. Overview State ──────────────────────────────────────────────────────
  const [overviewData, setOverviewData] = useState<any>(null)

  // ─── 2. Users State ─────────────────────────────────────────────────────────
  const [users, setUsers] = useState<any[]>([])
  const [userSearch, setUserSearch] = useState('')
  const [planFilter, setPlanFilter] = useState('all')
  const [statusFilter, setStatusFilter] = useState('all')
  const [userPage, setUserPage] = useState(0)
  const userPageSize = 25
  const [totalUsersCount, setTotalUsersCount] = useState(0)
  const [statusCounts, setStatusCounts] = useState<any>({
    all: 0,
    pending: 0,
    pending_approval: 0,
    active: 0,
    suspended: 0,
    non_payment: 0,
    deleted: 0,
  })
  const [loadingUsers, setLoadingUsers] = useState(false)
  const [downloadingPdfUserId, setDownloadingPdfUserId] = useState<string | null>(null)

  // User Detail Modal
  const [selectedUserDetail, setSelectedUserDetail] = useState<any>(null)
  const [loadingDetail, setLoadingDetail] = useState(false)

  // Action Modals State
  const [actionTargetUser, setActionTargetUser] = useState<any>(null)
  const [modalType, setModalType] = useState<
    'suspend' | 'reactivate' | 'change_plan' | 'grant_credits' | 'extend_trial' | 'adjust_limits' | 'reset_usage' | 'force_logout' | 'reset_password' | 'delete' | 'restore' | 'purge' | null
  >(null)
  const [actionReason, setActionReason] = useState('')
  const [confirmEmailInput, setConfirmEmailInput] = useState('')
  const [selectedNewPlan, setSelectedNewPlan] = useState('basic')
  const [entCustomPrice, setEntCustomPrice] = useState<string>('')
  const [entCustomCredits, setEntCustomCredits] = useState<string>('')
  const [entCustomBrands, setEntCustomBrands] = useState<string>('')
  const [entCustomPlatforms, setEntCustomPlatforms] = useState<string[]>(['facebook', 'instagram', 'linkedin', 'twitter', 'tiktok'])
  const [entNotes, setEntNotes] = useState<string>('')
  const [newPostsLimit, setNewPostsLimit] = useState(0)
  const [actionSubmitting, setActionSubmitting] = useState(false)
  const [isPermanentDelete, setIsPermanentDelete] = useState(false)
  const [isCreateUserModalOpen, setIsCreateUserModalOpen] = useState(false)

  // ─── 3. Usage & Feature Flags State ─────────────────────────────────────────
  const [usageReport, setUsageReport] = useState<any>(null)
  const [loadingUsage, setLoadingUsage] = useState(false)
  const [featureFlags, setFeatureFlags] = useState<any>({
    global_kill_switch: false,
    image_generation: true,
    video_generation: true,
    session_generation: true,
    autopilot_posting: true,
    website_scanner: true
  })
  const [savingFlags, setSavingFlags] = useState(false)

  // ─── 3b. AI Credentials State ───────────────────────────────────────────────
  const [aiCreds, setAiCreds] = useState<any>(null)
  const [loadingAiCreds, setLoadingAiCreds] = useState(false)
  const [apiKeyInput, setApiKeyInput] = useState('')
  const [showApiKey, setShowApiKey] = useState(false)
  const [selectedGeminiModel, setSelectedGeminiModel] = useState('models/gemini-2.5-flash')
  const [customGeminiModel, setCustomGeminiModel] = useState('')
  const [selectedImageModel, setSelectedImageModel] = useState('models/gemini-nano-banana-2.1')
  const [customImageModel, setCustomImageModel] = useState('')
  const [savingAiCreds, setSavingAiCreds] = useState(false)
  const [testingAiCreds, setTestingAiCreds] = useState(false)
  const [aiTestResult, setAiTestResult] = useState<any>(null)

  // ─── 4. Scan Logs State ─────────────────────────────────────────────────────
  const [scans, setScans] = useState<any[]>([])
  const [totalScans, setTotalScans] = useState(0)
  const [loadingScans, setLoadingScans] = useState(false)
  const [debugUrl, setDebugUrl] = useState('')
  const [debugResult, setDebugResult] = useState<any>(null)
  const [runningDebugScan, setRunningDebugScan] = useState(false)

  // ─── 5. Publishing Monitor State ───────────────────────────────────────────
  const [publishingData, setPublishingData] = useState<any>(null)
  const [loadingPublishing, setLoadingPublishing] = useState(false)

  // ─── 6. Plans Config State ──────────────────────────────────────────────────
  const [plansConfig, setPlansConfig] = useState<any>(null)
  const [savingPlans, setSavingPlans] = useState(false)

  // ─── 7. Audit Logs State ────────────────────────────────────────────────────
  const [auditLogs, setAuditLogs] = useState<any[]>([])
  const [auditActionFilter, setAuditActionFilter] = useState('all')
  const [auditSearch, setAuditSearch] = useState('')
  const [totalAuditCount, setTotalAuditCount] = useState(0)
  const [loadingAudit, setLoadingAudit] = useState(false)

  // ─── 8. System Health State ─────────────────────────────────────────────────
  const [systemHealth, setSystemHealth] = useState<any>(null)
  const [loadingHealth, setLoadingHealth] = useState(false)

  // ─── 9. Admin Team State ────────────────────────────────────────────────────
  const [adminTeam, setAdminTeam] = useState<any[]>([])
  const [loadingAdmins, setLoadingAdmins] = useState(false)
  const [newAdminEmail, setNewAdminEmail] = useState('')
  const [newAdminPassword, setNewAdminPassword] = useState('')
  const [newAdminName, setNewAdminName] = useState('')
  const [newAdminRole, setNewAdminRole] = useState('support_admin')
  const [creatingAdmin, setCreatingAdmin] = useState(false)
  const [editingAdmin, setEditingAdmin] = useState<any>(null)
  const [editAdminEmail, setEditAdminEmail] = useState('')
  const [editAdminName, setEditAdminName] = useState('')
  const [editAdminCurrentPw, setEditAdminCurrentPw] = useState('')
  const [editAdminNewPw, setEditAdminNewPw] = useState('')
  const [savingAdminCreds, setSavingAdminCreds] = useState(false)

  // ─── Initial Load ──────────────────────────────────────────────────────────
  useEffect(() => {
    loadOverview()
  }, [])

  useEffect(() => {
    if (activeTab === 'usage') { fetchUsageReport(); fetchFlags() }
    else if (activeTab === 'credentials') fetchAICredentials()
    else if (activeTab === 'plans') fetchPlans()
    else if (activeTab === 'audit') fetchAuditLogs()
    else if (activeTab === 'health') fetchHealth()
    else if (activeTab === 'admins') fetchAdmins()
  }, [activeTab])

  useEffect(() => {
    if (activeTab === 'users') {
      fetchUsers()
    }
  }, [activeTab, statusFilter, planFilter, userPage])

  const handleQuickApprove = async (userId: string, email: string) => {
    try {
      await adminApproveUser(userId)
      toast.success(`User ${email} approved! Sign-up unlocked.`)
      fetchUsers()
      if (overviewData) {
        setOverviewData((prev: any) => ({
          ...prev,
          pending_approvals_count: Math.max(0, (prev?.pending_approvals_count || 1) - 1)
        }))
      }
      if (selectedUserDetail) handleOpenUserDetail(userId)
    } catch (err: any) {
      toast.error(err.response?.data?.detail || 'Approval failed')
    }
  }

  const handleQuickToggleNonPayment = async (userId: string, email: string, currentVal: boolean) => {
    try {
      await adminSetNonPayment(userId, !currentVal)
      toast.success(`Non-payment status set to ${!currentVal} for ${email}`)
      fetchUsers()
      if (selectedUserDetail) handleOpenUserDetail(userId)
    } catch (err: any) {
      toast.error(err.response?.data?.detail || 'Failed to update non-payment status')
    }
  }

  const loadOverview = async () => {
    try {
      setLoading(true)
      const data = await getAdminOverview()
      setOverviewData(data)
      setAccessDenied(false)
    } catch (err: any) {
      if (err.response?.status === 403 || err.response?.status === 401) {
        setAccessDenied(true)
      } else {
        toast.error('Failed to load admin overview')
      }
    } finally {
      setLoading(false)
    }
  }

  const fetchUsers = async (overridePage?: number) => {
    const effPage = typeof overridePage === 'number' ? overridePage : userPage
    try {
      setLoadingUsers(true)
      const res = await getAdminUsers({
        search: userSearch.trim() || undefined,
        plan: planFilter !== 'all' ? planFilter : undefined,
        status: statusFilter,
        skip: effPage * userPageSize,
        limit: userPageSize
      })
      setUsers(res.users || [])
      setTotalUsersCount(res.total || 0)
      if (res.status_counts) {
        setStatusCounts(res.status_counts)
      }
    } catch (err: any) {
      toast.error('Failed to load users table')
    } finally {
      setLoadingUsers(false)
    }
  }

  const fetchUsageReport = async () => {
    try {
      setLoadingUsage(true)
      const res = await getAdminUsageReport()
      setUsageReport(res)
    } catch (err) {
      toast.error('Failed to load usage metrics')
    } finally {
      setLoadingUsage(false)
    }
  }

  const fetchFlags = async () => {
    try {
      const res = await getAdminFeatureFlags()
      setFeatureFlags(res)
    } catch (err) {
      console.error(err)
    }
  }

  const handleToggleFlag = async (key: string) => {
    setSavingFlags(true)
    try {
      const updated = { ...featureFlags, [key]: !featureFlags[key] }
      const res = await updateAdminFeatureFlags(updated)
      setFeatureFlags(res)
      toast.success(`Updated ${key} flag`)
    } catch (err: any) {
      toast.error(err.response?.data?.detail || 'Failed to update flag')
    } finally {
      setSavingFlags(false)
    }
  }

  // ─── AI Credentials Handlers ────────────────────────────────────────────────
  const fetchAICredentials = async () => {
    try {
      setLoadingAiCreds(true)
      const data = await getAdminAICredentials()
      setAiCreds(data)
      if (data.gemini_model) {
        setSelectedGeminiModel(data.gemini_model)
      }
      if (data.image_model) {
        setSelectedImageModel(data.image_model)
      }
      setApiKeyInput('')
      setAiTestResult(null)
    } catch (err: any) {
      toast.error('Failed to load AI credentials configuration')
    } finally {
      setLoadingAiCreds(false)
    }
  }

  const handleSaveAICredentials = async () => {
    try {
      setSavingAiCreds(true)
      const textModelToSave = selectedGeminiModel === 'custom' ? customGeminiModel.trim() : selectedGeminiModel
      const imageModelToSave = selectedImageModel === 'custom' ? customImageModel.trim() : selectedImageModel

      if (!textModelToSave) {
        toast.error('Please choose or enter a valid text generation model')
        setSavingAiCreds(false)
        return
      }
      if (!imageModelToSave) {
        toast.error('Please choose or enter a valid image generation model')
        setSavingAiCreds(false)
        return
      }

      const payload: any = {
        gemini_model: textModelToSave,
        image_model: imageModelToSave
      }

      if (apiKeyInput.trim()) {
        payload.gemini_api_key = apiKeyInput.trim()
      }

      const updated = await updateAdminAICredentials(payload)
      setAiCreds(updated)
      setApiKeyInput('')
      toast.success('AI credentials and model settings saved in database!')
    } catch (err: any) {
      toast.error(err.response?.data?.detail || 'Failed to update AI credentials')
    } finally {
      setSavingAiCreds(false)
    }
  }

  const handleTestAICredentials = async () => {
    try {
      setTestingAiCreds(true)
      setAiTestResult(null)
      const textModelToTest = selectedGeminiModel === 'custom' ? customGeminiModel.trim() : selectedGeminiModel
      const imageModelToTest = selectedImageModel === 'custom' ? customImageModel.trim() : selectedImageModel

      const payload: any = {
        gemini_model: textModelToTest,
        image_model: imageModelToTest
      }

      if (apiKeyInput.trim()) {
        payload.gemini_api_key = apiKeyInput.trim()
      }

      const res = await testAdminAICredentials(payload)
      setAiTestResult(res)
      if (res.status === 'pass') {
        toast.success('AI credentials verified successfully!')
      } else {
        toast.error(res.message || 'Connection test failed')
      }
    } catch (err: any) {
      const msg = err.response?.data?.detail || 'Failed to run test connection'
      setAiTestResult({
        status: 'fail',
        message: msg,
        text_model: { status: 'fail', error: msg },
        image_model: { status: 'fail', error: msg }
      })
      toast.error(msg)
    } finally {
      setTestingAiCreds(false)
    }
  }

  const fetchScans = async () => {
    try {
      setLoadingScans(true)
      const res = await getAdminScans({ limit: 50 })
      setScans(res.scans || [])
      setTotalScans(res.total || 0)
    } catch (err) {
      toast.error('Failed to load scans')
    } finally {
      setLoadingScans(false)
    }
  }

  const handleRunDebugScan = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!debugUrl.trim()) return
    setRunningDebugScan(true)
    setDebugResult(null)
    try {
      const res = await adminTestScan(debugUrl.trim())
      setDebugResult(res)
      if (res.success) toast.success('Debug scan completed!')
      else toast.error(res.error || 'Scan encountered error')
    } catch (err: any) {
      toast.error(err.response?.data?.detail || 'Test scan failed')
    } finally {
      setRunningDebugScan(false)
    }
  }

  const fetchPublishingMonitor = async () => {
    try {
      setLoadingPublishing(true)
      const res = await getAdminPublishingMonitor()
      setPublishingData(res)
    } catch (err) {
      toast.error('Failed to load publishing monitor')
    } finally {
      setLoadingPublishing(false)
    }
  }

  const handleRetryPublishingPost = async (postId: string) => {
    try {
      await adminRetryPost(postId)
      toast.success('Post re-queued for publishing')
      fetchPublishingMonitor()
    } catch (err: any) {
      toast.error(err.response?.data?.detail || 'Failed to retry post')
    }
  }

  const fetchPlans = async () => {
    try {
      const res = await getAdminPlans()
      setPlansConfig(res)
    } catch (err) {
      toast.error('Failed to load plan definitions')
    }
  }

  const handleSavePlans = async () => {
    setSavingPlans(true)
    try {
      const res = await updateAdminPlans(plansConfig)
      setPlansConfig(res)
      toast.success('Plan definitions saved successfully!')
    } catch (err: any) {
      toast.error(err.response?.data?.detail || 'Failed to save plans')
    } finally {
      setSavingPlans(false)
    }
  }

  const fetchAuditLogs = async () => {
    try {
      setLoadingAudit(true)
      const res = await getAdminAuditLogs({
        action: auditActionFilter !== 'all' ? auditActionFilter : undefined,
        search: auditSearch || undefined,
        limit: 50
      })
      setAuditLogs(res.logs || [])
      setTotalAuditCount(res.total || 0)
    } catch (err) {
      toast.error('Failed to load audit logs')
    } finally {
      setLoadingAudit(false)
    }
  }

  const fetchHealth = async () => {
    try {
      setLoadingHealth(true)
      const res = await getAdminSystemHealth()
      setSystemHealth(res)
    } catch (err) {
      toast.error('Failed to load system health')
    } finally {
      setLoadingHealth(false)
    }
  }

  const fetchAdmins = async () => {
    try {
      setLoadingAdmins(true)
      const res = await getAdminTeam()
      setAdminTeam(res || [])
    } catch (err) {
      toast.error('Failed to load admin team')
    } finally {
      setLoadingAdmins(false)
    }
  }

  const handleCreateAdmin = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!newAdminEmail || !newAdminPassword) return
    setCreatingAdmin(true)
    try {
      await adminCreateAdmin({
        email: newAdminEmail,
        password: newAdminPassword,
        full_name: newAdminName || 'Admin Team Member',
        role: newAdminRole
      })
      toast.success('Administrator account created!')
      setNewAdminEmail('')
      setNewAdminPassword('')
      setNewAdminName('')
      fetchAdmins()
    } catch (err: any) {
      toast.error(err.response?.data?.detail || 'Failed to create admin')
    } finally {
      setCreatingAdmin(false)
    }
  }

  const handleUpdateAdminRole = async (adminId: string, role: string) => {
    try {
      await adminUpdateAdminRole(adminId, role)
      toast.success(`Role updated to ${role}`)
      fetchAdmins()
    } catch (err: any) {
      toast.error(err.response?.data?.detail || 'Failed to update role')
    }
  }

  const handleOpenEditAdminCreds = (adminObj: any) => {
    setEditingAdmin(adminObj)
    setEditAdminEmail(adminObj.email || '')
    setEditAdminName(adminObj.full_name || '')
    setEditAdminCurrentPw('')
    setEditAdminNewPw('')
  }

  const handleSaveAdminCredentials = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!editingAdmin) return
    setSavingAdminCreds(true)
    try {
      const payload: any = {
        email: editAdminEmail.trim(),
        full_name: editAdminName.trim(),
      }
      if (editAdminCurrentPw.trim()) payload.current_password = editAdminCurrentPw.trim()
      if (editAdminNewPw.trim()) payload.new_password = editAdminNewPw.trim()

      const res = await adminUpdateAdminCredentials(editingAdmin.id, payload)
      if (res?.token && typeof window !== 'undefined') {
        localStorage.setItem('brandflux_token', res.token)
        sessionStorage.setItem('brandflux_token', res.token)
        document.cookie = `brandflux_token=${res.token}; path=/; max-age=604800; SameSite=Lax;`
      }
      if (res?.admin?.email && overviewData?.admin?.email === editingAdmin.email) {
        setOverviewData((prev: any) => prev ? ({ ...prev, admin: { ...prev.admin, email: res.admin.email } }) : prev)
      }
      toast.success(res?.message || 'Admin credentials updated!')
      setEditingAdmin(null)
      fetchAdmins()
    } catch (err: any) {
      toast.error(err.response?.data?.detail || 'Failed to update admin credentials')
    } finally {
      setSavingAdminCreds(false)
    }
  }

  // ─── User Detail & Export ──────────────────────────────────────────────────
  const handleOpenUserDetail = async (userId: string) => {
    setLoadingDetail(true)
    setSelectedUserDetail(null)
    try {
      const data = await getAdminUserDetail(userId)
      setSelectedUserDetail(data)
    } catch (err: any) {
      toast.error(err.response?.data?.detail || 'Failed to load user details')
    } finally {
      setLoadingDetail(false)
    }
  }

  const handleDownloadUserPdf = async (userId: string, emailHint?: string) => {
    setDownloadingPdfUserId(userId)
    try {
      await adminDownloadUserPdf(userId, emailHint)
      toast.success('Account PDF report downloaded!')
    } catch (err: any) {
      toast.error(err.response?.data?.detail || 'Failed to generate user PDF report')
    } finally {
      setDownloadingPdfUserId(null)
    }
  }

  const handleExportUser = async (userId: string, emailHint?: string) => {
    await handleDownloadUserPdf(userId, emailHint)
  }

  // ─── Modal Action Executor ─────────────────────────────────────────────────
  const executeUserAction = async () => {
    if (!actionTargetUser || !modalType) return
    setActionSubmitting(true)

    try {
      if (modalType === 'suspend') {
        await adminSuspendUser(actionTargetUser.id, actionReason)
        toast.success(`User ${actionTargetUser.email} has been suspended`)
      } else if (modalType === 'reactivate') {
        await adminReactivateUser(actionTargetUser.id, actionReason)
        toast.success(`User ${actionTargetUser.email} reactivated`)
      } else if (modalType === 'change_plan') {
        const payload: any = {
          plan_id: selectedNewPlan,
          reason: actionReason || 'Plan activated by admin'
        }
        if (selectedNewPlan === 'enterprise') {
          if (entCustomPrice.trim() !== '') payload.custom_price_usd = parseInt(entCustomPrice, 10)
          if (entCustomCredits.trim() !== '') payload.custom_monthly_credits = parseInt(entCustomCredits, 10)
          if (entCustomBrands.trim() !== '') payload.custom_brands_limit = parseInt(entCustomBrands, 10)
          payload.custom_allowed_platforms = entCustomPlatforms
          if (entNotes.trim() !== '') payload.enterprise_notes = entNotes.trim()
        }
        await api.post(`/admin/users/${actionTargetUser.id}/activate-plan`, payload)
        toast.success(`Plan updated to ${selectedNewPlan.toUpperCase()}`)
      } else if (modalType === 'grant_credits') {
        await api.post(`/admin/users/${actionTargetUser.id}/grant-credits`, {
          amount: newPostsLimit || 20,
          reason: actionReason || 'Manual grant by admin'
        })
        toast.success(`Granted credits to ${actionTargetUser.email}`)
      } else if (modalType === 'extend_trial') {
        await api.post(`/admin/users/${actionTargetUser.id}/extend-trial`, {
          days: newPostsLimit || 14,
          reason: actionReason || 'Trial extended by admin'
        })
        toast.success(`Extended trial for ${actionTargetUser.email}`)
      } else if (modalType === 'adjust_limits') {
        await adminAdjustUserLimits(actionTargetUser.id, {
          posts_used_this_month: newPostsLimit,
          reason: actionReason
        })
        toast.success(`Limits updated for ${actionTargetUser.email}`)
      } else if (modalType === 'reset_usage') {
        await adminResetUserUsage(actionTargetUser.id)
        toast.success(`Monthly usage reset for ${actionTargetUser.email}`)
      } else if (modalType === 'force_logout') {
        await adminForceLogoutUser(actionTargetUser.id)
        toast.success(`Active sessions revoked for ${actionTargetUser.email}`)
      } else if (modalType === 'reset_password') {
        await adminResetPassword(actionTargetUser.id)
        toast.success(`Password reset dispatched for ${actionTargetUser.email}`)
      } else if (modalType === 'delete') {
        if (confirmEmailInput.trim().toLowerCase() !== actionTargetUser.email.toLowerCase()) {
          toast.error(`Confirmation mismatch. Please type the user's exact email address (${actionTargetUser.email}).`)
          setActionSubmitting(false)
          return
        }
        if (isPermanentDelete) {
          await adminPurgeUser(actionTargetUser.id)
          toast.success(`User ${actionTargetUser.email} permanently purged from system.`)
        } else {
          await adminDeleteUser(actionTargetUser.id, confirmEmailInput, actionReason)
          toast.success(`User ${actionTargetUser.email} soft-deleted. Account blocked, restorable for 30 days.`)
        }
      } else if (modalType === 'restore') {
        await adminRestoreUser(actionTargetUser.id)
        toast.success(`User ${actionTargetUser.email} restored successfully`)
      } else if (modalType === 'purge') {
        await adminPurgeUser(actionTargetUser.id)
        toast.success(`User ${actionTargetUser.email} permanently purged from platform`)
      }

      setModalType(null)
      setActionTargetUser(null)
      setActionReason('')
      setConfirmEmailInput('')
      fetchUsers()
      if (selectedUserDetail) handleOpenUserDetail(actionTargetUser.id)
    } catch (err: any) {
      toast.error(err.response?.data?.detail || 'Action failed')
    } finally {
      setActionSubmitting(false)
    }
  }

  if (accessDenied) {
    return (
      <div className="min-h-[70vh] flex flex-col items-center justify-center text-center p-6 space-y-4">
        <div className="h-16 w-16 rounded-3xl bg-danger/15 border border-danger/40 flex items-center justify-center text-danger">
          <ShieldAlert className="h-8 w-8 text-danger" />
        </div>
        <h2 className="text-2xl font-black text-text">Access Forbidden (403)</h2>
        <p className="text-sm text-muted max-w-md">
          You do not have administrative credentials to view the Brandflux Admin Portal.
          This environment is strictly restricted to platform managers.
        </p>
      </div>
    )
  }

  return (
    <div className="space-y-8 max-w-7xl mx-auto pb-16">
      {/* ─── TAB 1: OVERVIEW ─── */}
      {activeTab === 'overview' && (
        <div className="space-y-6">
          {/* Pending Sign-Ups Attention Card (Instruction 1 & 8) */}
          {Boolean(overviewData?.pending_approvals_count && overviewData.pending_approvals_count > 0) && (
            <div className="p-5 rounded-2xl bg-amber-500/15 border border-amber-500/30 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 text-amber-200 shadow-lg">
              <div className="flex items-center gap-3">
                <div className="h-10 w-10 rounded-xl bg-amber-500/20 border border-amber-500/40 flex items-center justify-center text-amber-300 shrink-0">
                  <Lock className="h-5 w-5" />
                </div>
                <div>
                  <h4 className="font-extrabold text-sm text-amber-100 flex items-center gap-2">
                    <span>{overviewData.pending_approvals_count} Sign-Up{overviewData.pending_approvals_count > 1 ? 's' : ''} Locked Awaiting Approval</span>
                    <span className="px-2 py-0.5 rounded-full bg-amber-500 text-black text-[10px] font-black uppercase">Action Required</span>
                  </h4>
                  <p className="text-xs text-amber-300/80">
                    New user accounts remain locked until an administrator reviews and approves them.
                  </p>
                </div>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <button
                  onClick={() => setActiveTab('approvals')}
                  className="px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-black font-extrabold text-xs transition flex items-center gap-1.5 shadow-sm"
                >
                  <span>Review Payment Approvals ({overviewData.pending_approvals_count})</span>
                  <ChevronRight className="h-4 w-4" />
                </button>
              </div>
            </div>
          )}

          {/* Key Metric KPI Cards */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="p-5 rounded-2xl bg-surface border border-border shadow-sm">
              <span className="text-xs font-bold text-muted uppercase tracking-wider block">Total Users</span>
              <p className="text-3xl font-extrabold text-text mt-1">{overviewData?.total_users || 0}</p>
              <div className="mt-2 text-[11px] text-muted flex items-center gap-1 font-semibold">
                <span className="text-emerald-400 font-extrabold">+{overviewData?.new_signups_7d || 0}</span> in last 7 days
              </div>
            </div>

            <div className="p-5 rounded-2xl bg-surface border border-border shadow-sm">
              <span className="text-xs font-bold text-muted uppercase tracking-wider block">Active Users (30d)</span>
              <p className="text-3xl font-extrabold text-text mt-1">{overviewData?.active_users || 0}</p>
              <div className="mt-2 text-[11px] text-muted font-semibold">
                Engaged with daily sessions
              </div>
            </div>

            <div className="p-5 rounded-2xl bg-surface border border-border shadow-sm">
              <span className="text-xs font-bold text-muted uppercase tracking-wider block">Generated Posts</span>
              <p className="text-3xl font-extrabold text-primary-light mt-1">{overviewData?.posts_generated || 0}</p>
              <div className="mt-2 text-[11px] text-muted font-semibold">
                Platform-wide content created
              </div>
            </div>

            <div className="p-5 rounded-2xl bg-surface border border-border shadow-sm">
              <span className="text-xs font-bold text-muted uppercase tracking-wider block">Total AI Spend</span>
              <p className="text-3xl font-extrabold text-accent mt-1">${overviewData?.total_ai_cost || '0.00'}</p>
              <div className="mt-2 text-[11px] text-danger font-semibold flex items-center gap-1">
                <AlertTriangle className="h-3 w-3" />
                <span>{overviewData?.failures_count || 0} retries / fallbacks</span>
              </div>
            </div>
          </div>

          {/* 14-Day Activity & Spend Visual Bar Grid */}
          <div className="p-6 rounded-3xl bg-surface border border-border shadow-xl">
            <h3 className="text-sm font-extrabold text-text flex items-center gap-2 mb-4">
              <TrendingUp className="h-4 w-4 text-primary-light" />
              <span>14-Day Platform AI Spend &amp; Generation Volume</span>
            </h3>

            <div className="grid grid-cols-7 sm:grid-cols-14 gap-2 text-center pt-2">
              {(overviewData?.ai_cost_per_day || []).map((day: any) => (
                <div key={day.full_date} className="p-2.5 rounded-xl bg-surface-secondary border border-border flex flex-col justify-between h-28">
                  <span className="text-[10px] font-bold text-muted">{day.date}</span>
                  <div>
                    <span className="text-xs font-extrabold text-text block">{day.generations}</span>
                    <span className="text-[9px] text-muted block">gens</span>
                  </div>
                  <span className="text-[10px] font-mono font-bold text-accent">${day.cost.toFixed(2)}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* ─── TAB: PLATFORM INTEGRATIONS ─── */}
      {activeTab === 'integrations' && <AdminIntegrationsTab />}

      {/* ─── TAB 2: USERS & ACCOUNTS ─── */}
      {activeTab === 'users' && (
        <div className="space-y-4">
          {/* Quick Status Filter Pills */}
          <div className="flex items-center gap-2 overflow-x-auto pb-1 scrollbar-none">
            {[
              { id: 'all', label: 'All Users', count: statusCounts.all },
              { id: 'pending', label: 'Pending Users', count: statusCounts.pending, badgeClass: 'bg-amber-500/20 text-amber-300' },
              { id: 'active', label: 'Active Users', count: statusCounts.active, badgeClass: 'bg-emerald-500/20 text-emerald-300' },
              { id: 'suspended', label: 'Suspended Users', count: statusCounts.suspended, badgeClass: 'bg-danger/20 text-danger' },
              { id: 'deleted', label: 'Deleted', count: statusCounts.deleted, badgeClass: 'bg-zinc-500/20 text-zinc-300' }
            ].map((pill: any) => {
              const isActive = statusFilter === pill.id || (pill.id === 'pending' && statusFilter === 'pending_approval')
              return (
                <button
                  key={pill.id}
                  onClick={() => {
                    setUserPage(0)
                    setStatusFilter(pill.id)
                  }}
                  className={`px-3.5 py-1.5 rounded-xl text-xs font-bold transition flex items-center gap-2 whitespace-nowrap ${isActive
                    ? 'bg-accent text-black font-extrabold shadow-sm'
                    : 'bg-surface border border-border text-muted hover:text-text hover:bg-surface-secondary'
                    }`}
                >
                  <span>{pill.label}</span>
                  <span className={`px-1.5 py-0.5 rounded-full text-[10px] font-black ${isActive ? 'bg-black/20 text-black' : pill.badgeClass || 'bg-surface-secondary text-muted'}`}>
                    {pill.count ?? 0}
                  </span>
                </button>
              )
            })}
          </div>

          {/* Search and Filters Ribbon */}
          <div className="flex flex-col sm:flex-row items-center justify-between gap-3 p-4 rounded-2xl bg-surface border border-border">
            <div className="relative flex-1 w-full sm:w-auto flex items-center gap-2">
              <div className="relative flex-1">
                <Search className="h-4 w-4 text-muted absolute left-3.5 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  placeholder="Search customer, company, or approver email..."
                  value={userSearch}
                  onChange={e => setUserSearch(e.target.value)}
                  onKeyDown={e => {
                    if (e.key === 'Enter') {
                      setUserPage(0)
                      fetchUsers(0)
                    }
                  }}
                  className="w-full pl-10 pr-4 py-2 bg-surface-secondary border border-border rounded-xl text-xs text-text focus:outline-none focus:border-primary"
                />
              </div>
              {userSearch.trim() !== '' && (
                <button
                  type="button"
                  onClick={() => {
                    setUserSearch('')
                    setUserPage(0)
                    getAdminUsers({
                      plan: planFilter !== 'all' ? planFilter : undefined,
                      status: statusFilter,
                      skip: 0,
                      limit: userPageSize
                    }).then(res => {
                      setUsers(res.users || [])
                      setTotalUsersCount(res.total || 0)
                      if (res.status_counts) setStatusCounts(res.status_counts)
                    })
                  }}
                  className="px-2.5 py-2 rounded-xl bg-surface-secondary border border-border text-muted hover:text-text text-xs font-bold"
                  title="Clear search"
                >
                  Clear
                </button>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2 w-full sm:w-auto">
              <select
                value={planFilter}
                onChange={e => {
                  setUserPage(0)
                  setPlanFilter(e.target.value)
                }}
                className="px-3 py-2 bg-surface-secondary border border-border rounded-xl text-xs font-bold text-text focus:outline-none"
              >
                <option value="all">All Plans</option>
                <option value="basic">Basic ($20)</option>
                <option value="pro">Pro ($40)</option>
                <option value="premium">Premium ($90)</option>
                <option value="enterprise">Enterprise</option>
                <option value="trial">Free Trial</option>
              </select>

              <select
                value={statusFilter === 'pending_approval' ? 'pending' : (statusFilter === 'non_payment' ? 'all' : statusFilter)}
                onChange={e => {
                  setUserPage(0)
                  setStatusFilter(e.target.value)
                }}
                className="px-3 py-2 bg-surface-secondary border border-border rounded-xl text-xs font-bold text-text focus:outline-none"
              >
                <option value="all">All Statuses</option>
                <option value="pending">Pending Users</option>
                <option value="active">Active Users</option>
                <option value="suspended">Suspended Users</option>
                <option value="deleted">Deleted</option>
              </select>

              <button
                onClick={() => {
                  setUserPage(0)
                  fetchUsers(0)
                }}
                className="p-2 bg-surface-secondary hover:bg-surface-hover border border-border rounded-xl text-text transition"
                title="Search / Refresh users"
              >
                <RefreshCw className={`h-4 w-4 ${loadingUsers ? 'animate-spin text-accent' : ''}`} />
              </button>

              <button
                type="button"
                onClick={() => setIsCreateUserModalOpen(true)}
                className="px-3.5 py-2 bg-primary hover:bg-primary-hover text-white rounded-xl text-xs font-bold transition flex items-center gap-1.5 shadow-sm whitespace-nowrap"
              >
                <Plus className="h-4 w-4" />
                <span>Create Free Account</span>
              </button>
            </div>
          </div>

          {/* Users Table */}
          <div className="p-4 sm:p-6 rounded-3xl bg-surface border border-border shadow-xl overflow-x-auto space-y-4">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-border text-muted uppercase text-[10px] tracking-wider font-extrabold">
                  <th className="py-3 px-3">Customer Account</th>
                  <th className="py-3 px-3">Plan</th>
                  <th className="py-3 px-3">Credits</th>
                  <th className="py-3 px-3">Cost to Us</th>
                  <th className="py-3 px-3">Margin</th>
                  <th className="py-3 px-3">Abuse Flags</th>
                  <th className="py-3 px-3">Status</th>
                  <th className="py-3 px-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {users.length === 0 && !loadingUsers ? (
                  <tr>
                    <td colSpan={8} className="py-10 text-center text-muted">
                      <Users className="h-7 w-7 mx-auto mb-2 opacity-30" />
                      <p className="font-bold text-text text-xs">No customer accounts match the selected filter.</p>
                      <p className="text-[11px] text-muted mt-0.5">
                        Administrator accounts are managed separately in the Admin Team tab, and Approver accounts appear nested beneath their parent customer account.
                      </p>
                    </td>
                  </tr>
                ) : (
                  users.map(u => (
                    <Fragment key={u.id}>
                      <tr className="hover:bg-surface-secondary/50 transition">
                        <td className="py-3 px-3">
                          <div className="flex items-center gap-2 flex-wrap">
                            <span className="font-bold text-text">{u.email}</span>
                            {u.upgrade_requested_plan && (
                              <span className="px-1.5 py-0.5 rounded text-[9px] font-black uppercase bg-accent text-black animate-pulse">
                                Req: {u.upgrade_requested_plan}
                              </span>
                            )}
                            {u.approvers?.length > 0 && (
                              <span className="px-1.5 py-0.5 rounded-md text-[9px] font-extrabold bg-indigo-500/15 text-indigo-300 border border-indigo-500/30">
                                {u.approvers.length} Approver{u.approvers.length === 1 ? '' : 's'}
                              </span>
                            )}
                          </div>
                          <div className="text-[11px] text-muted">
                            {u.full_name || 'No name'} &bull; {u.primary_brand_name ? `${u.primary_brand_name} (${u.brands_count})` : `${u.brands_count} company`}
                          </div>
                        </td>
                        <td className="py-3 px-3">
                          <div className="flex flex-col gap-0.5">
                            <span className="px-2 py-0.5 rounded-md font-extrabold text-[10px] bg-primary/15 text-primary-light border border-primary/30 w-fit">
                              {u.plan}
                            </span>
                            {u.is_non_payment && (
                              <span className="text-[9px] text-purple-300 font-bold">
                                Complimentary ($0)
                              </span>
                            )}
                            {u.trial_days_left !== null && u.trial_days_left !== undefined && (
                              <span className="text-[9px] text-amber-400 font-bold">
                                {u.trial_days_left}d trial left
                              </span>
                            )}
                          </div>
                        </td>
                        <td className="py-3 px-3 font-semibold text-text">
                          <div className="text-xs font-bold text-text">
                            {u.is_non_payment ? (
                              <span className="text-emerald-400 font-extrabold">Unlimited</span>
                            ) : (
                              `${u.credits_balance ?? 0} left`
                            )}
                          </div>
                          <div className="text-[10px] text-muted">{u.credits_used ?? u.posts_used_this_month ?? 0} used</div>
                        </td>
                        <td className="py-3 px-3 font-mono font-bold text-text">
                          ${u.cost_to_us?.toFixed(2) ?? '0.00'}
                        </td>
                        <td className="py-3 px-3 font-mono font-bold">
                          <span className={u.margin_pct >= 55 ? 'text-emerald-400' : u.margin_pct > 0 ? 'text-amber-400' : 'text-muted'}>
                            {u.margin_pct !== undefined ? `${u.margin_pct}%` : '—'}
                          </span>
                        </td>
                        <td className="py-3 px-3">
                          {u.abuse_flags && u.abuse_flags.length > 0 ? (
                            <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-danger/20 text-danger border border-danger/40">
                              {u.abuse_flags.length} Flag(s)
                            </span>
                          ) : (
                            <span className="text-[10px] text-emerald-400 font-bold">✓ Clean</span>
                          )}
                        </td>
                        <td className="py-3 px-3">
                          <div className="flex flex-col gap-1">
                            {u.is_deleted ? (
                              <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-amber-500/20 text-amber-400 border border-amber-500/30 w-fit">
                                Soft Deleted
                              </span>
                            ) : u.is_suspended ? (
                              <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-danger/20 text-danger border border-danger/40 w-fit">Suspended</span>
                            ) : !u.is_approved ? (
                              <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-amber-500/20 text-amber-300 border border-amber-500/30 w-fit flex items-center gap-1">
                                <Lock className="h-2.5 w-2.5" />
                                <span>Pending</span>
                              </span>
                            ) : (
                              <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-500/20 text-emerald-400 border border-emerald-500/30 w-fit flex items-center gap-1">
                                <Check className="h-2.5 w-2.5" />
                                <span>Active</span>
                              </span>
                            )}
                          </div>
                        </td>
                        <td className="py-3 px-3 text-right">
                          <div className="flex items-center justify-end gap-1.5">
                            <button
                              onClick={() => handleDownloadUserPdf(u.id, u.email)}
                              disabled={downloadingPdfUserId === u.id}
                              className="px-2.5 py-1 rounded-lg bg-surface-secondary hover:bg-surface-hover border border-border text-text font-bold text-[10px] inline-flex items-center gap-1 disabled:opacity-50"
                              title="Generate & Download User Account PDF Report"
                            >
                              {downloadingPdfUserId === u.id ? (
                                <Loader2 className="h-3 w-3 animate-spin text-accent" />
                              ) : (
                                <FileText className="h-3 w-3 text-primary-light" />
                              )}
                              <span>View</span>
                            </button>
                            <button
                              onClick={() => handleOpenUserDetail(u.id)}
                              className="p-1 rounded-lg bg-surface-secondary hover:bg-surface-hover border border-border text-muted hover:text-text"
                              title="Inspect Account & Quick Actions"
                            >
                              <Eye className="h-3.5 w-3.5" />
                            </button>
                            <button
                              onClick={() => {
                                setActionTargetUser(u)
                                const pLower = (u.plan_id || u.plan || 'basic').toLowerCase()
                                setSelectedNewPlan(['basic', 'pro', 'premium', 'enterprise', 'trial'].includes(pLower) ? pLower : 'basic')
                                setEntCustomPrice(u.custom_price_usd != null ? String(u.custom_price_usd) : '')
                                setEntCustomCredits(u.custom_monthly_credits != null ? String(u.custom_monthly_credits) : '')
                                setEntCustomBrands(u.custom_brands_limit != null ? String(u.custom_brands_limit) : '')
                                setEntCustomPlatforms(u.custom_allowed_platforms || ['facebook', 'instagram', 'linkedin', 'twitter', 'tiktok'])
                                setEntNotes(u.enterprise_notes || '')
                                setModalType('change_plan')
                              }}
                              className="px-2 py-1 rounded-lg bg-accent/15 text-accent border border-accent/30 hover:bg-accent/25 font-bold text-[10px]"
                              title="Activate / Change Plan"
                            >
                              Plan
                            </button>
                            <button
                              onClick={() => {
                                setActionTargetUser(u)
                                setNewPostsLimit(20)
                                setModalType('grant_credits')
                              }}
                              className="px-2 py-1 rounded-lg bg-surface-secondary hover:bg-surface-hover border border-border text-primary-light font-bold text-[10px]"
                              title="Grant Credits"
                            >
                              +Credits
                            </button>
                            {u.trial_days_left !== null && (
                              <button
                                onClick={() => {
                                  setActionTargetUser(u)
                                  setNewPostsLimit(14)
                                  setModalType('extend_trial')
                                }}
                                className="px-2 py-1 rounded-lg bg-surface-secondary hover:bg-surface-hover border border-border text-amber-400 font-bold text-[10px]"
                                title="Extend Trial"
                              >
                                +Trial
                              </button>
                            )}
                            {u.is_deleted ? (
                              <>
                                <button
                                  onClick={() => { setActionTargetUser(u); setModalType('restore') }}
                                  className="p-1 rounded-lg bg-emerald-500/15 text-emerald-400 border border-emerald-500/30 hover:bg-emerald-500/25"
                                  title="Restore User Account"
                                >
                                  <RotateCcw className="h-3.5 w-3.5" />
                                </button>
                                <button
                                  onClick={() => handleDownloadUserPdf(u.id, u.email)}
                                  className="p-1 rounded-lg bg-surface-secondary hover:bg-surface-hover border border-border text-muted hover:text-text"
                                  title="Download Account PDF Report"
                                >
                                  <Download className="h-3.5 w-3.5" />
                                </button>
                                <button
                                  onClick={() => { setActionTargetUser(u); setModalType('purge') }}
                                  className="p-1 rounded-lg bg-danger/15 text-danger border border-danger/40 hover:bg-danger/25"
                                  title="Permanently Purge Data"
                                >
                                  <Trash2 className="h-3.5 w-3.5" />
                                </button>
                              </>
                            ) : (
                              <>
                                {u.is_suspended ? (
                                  <button
                                    onClick={() => { setActionTargetUser(u); setModalType('reactivate') }}
                                    className="p-1 rounded-lg bg-emerald-500/10 text-emerald-400 border border-emerald-500/30 hover:bg-emerald-500/20"
                                    title="Reactivate"
                                  >
                                    <Check className="h-3.5 w-3.5" />
                                  </button>
                                ) : (
                                  <button
                                    onClick={() => { setActionTargetUser(u); setModalType('suspend') }}
                                    className="p-1 rounded-lg bg-danger/10 text-danger border border-danger/30 hover:bg-danger/20"
                                    title="Suspend"
                                  >
                                    <Ban className="h-3.5 w-3.5" />
                                  </button>
                                )}
                                <button
                                  onClick={() => { setActionTargetUser(u); setModalType('force_logout') }}
                                  className="p-1 rounded-lg bg-surface-secondary hover:bg-surface-hover border border-border text-muted hover:text-text"
                                  title="Force Logout"
                                >
                                  <LogOut className="h-3.5 w-3.5" />
                                </button>
                                <button
                                  onClick={() => handleDownloadUserPdf(u.id, u.email)}
                                  className="p-1 rounded-lg bg-surface-secondary hover:bg-surface-hover border border-border text-muted hover:text-text"
                                  title="Download Account PDF Report"
                                >
                                  <Download className="h-3.5 w-3.5" />
                                </button>
                                <button
                                  onClick={() => { setActionTargetUser(u); setModalType('delete'); setConfirmEmailInput(''); }}
                                  className="p-1 rounded-lg bg-danger/10 text-danger border border-danger/30 hover:bg-danger/20"
                                  title="Delete (Soft-delete with 30-day grace)"
                                >
                                  <Trash2 className="h-3.5 w-3.5" />
                                </button>
                              </>
                            )}
                          </div>
                        </td>
                      </tr>

                      {/* Nested Approver Accounts Associated Under This Parent Creator Account */}
                      {Array.isArray(u.approvers) && u.approvers.length > 0 && (
                        <tr className="bg-surface-secondary/35">
                          <td colSpan={8} className="py-2.5 px-4 pl-8 border-l-2 border-indigo-500/50">
                            <div className="space-y-1.5">
                              <div className="flex items-center gap-1.5 text-[10px] font-extrabold uppercase tracking-wider text-indigo-300">
                                <CornerDownRight className="h-3.5 w-3.5 text-indigo-400 shrink-0" />
                                <UserCheck className="h-3.5 w-3.5 text-indigo-400 shrink-0" />
                                <span>Associated Approver Account(s) Under {u.email}</span>
                              </div>
                              <div className="grid grid-cols-1 md:grid-cols-2 gap-2 pl-4">
                                {u.approvers.map((ap: any) => (
                                  <div
                                    key={ap.member_id || ap.email}
                                    className="px-3 py-2 rounded-xl bg-surface border border-border/80 flex items-center justify-between gap-2 text-[11px]"
                                  >
                                    <div className="min-w-0">
                                      <div className="font-bold text-text truncate">
                                        {ap.full_name} <span className="text-muted font-normal">({ap.email})</span>
                                      </div>
                                      <div className="text-[10px] text-muted truncate">
                                        Belongs to <span className="text-text font-semibold">{ap.parent_user_email}</span> &bull; Brand: <span className="text-text">{ap.brand_name}</span> &bull; Inherits {ap.inherited_plan} Plan (No Separate Credits)
                                      </div>
                                    </div>
                                    <span
                                      className={`px-2 py-0.5 rounded-full text-[9px] font-extrabold uppercase shrink-0 border ${ap.status === 'active'
                                        ? 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30'
                                        : 'bg-amber-500/15 text-amber-300 border-amber-500/30'
                                        }`}
                                    >
                                      {ap.status === 'active' ? 'Active Approver' : 'Invited'}
                                    </span>
                                  </div>
                                ))}
                              </div>
                            </div>
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  ))
                )}
              </tbody>
            </table>

            {/* Pagination Footer */}
            {totalUsersCount > 0 && (
              <div className="pt-3 border-t border-border flex flex-col sm:flex-row items-center justify-between gap-3 text-xs text-muted">
                <span>
                  Showing <strong className="text-text">{Math.min(totalUsersCount, userPage * userPageSize + 1)}</strong>–<strong className="text-text">{Math.min(totalUsersCount, userPage * userPageSize + users.length)}</strong> of <strong className="text-text">{totalUsersCount}</strong> customer account{totalUsersCount === 1 ? '' : 's'}
                </span>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={userPage === 0 || loadingUsers}
                    onClick={() => setUserPage(p => Math.max(0, p - 1))}
                    className="px-3 py-1.5 rounded-xl bg-surface-secondary border border-border text-text font-bold inline-flex items-center gap-1 disabled:opacity-40 hover:bg-surface-hover transition"
                  >
                    <ChevronLeft className="h-3.5 w-3.5" />
                    <span>Previous</span>
                  </button>
                  <span className="text-[11px] font-mono px-2">
                    Page {userPage + 1} of {Math.max(1, Math.ceil(totalUsersCount / userPageSize))}
                  </span>
                  <button
                    type="button"
                    disabled={(userPage + 1) * userPageSize >= totalUsersCount || loadingUsers}
                    onClick={() => setUserPage(p => p + 1)}
                    className="px-3 py-1.5 rounded-xl bg-surface-secondary border border-border text-text font-bold inline-flex items-center gap-1 disabled:opacity-40 hover:bg-surface-hover transition"
                  >
                    <span>Next</span>
                    <ChevronRight className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* ─── TAB: EMAIL LOGS & COMPOSE ─── */}
      {activeTab === 'emails' && (
        <AdminEmailsTab onNavigateToSmtp={() => setActiveTab('smtp')} />
      )}

      {/* ─── TAB 3: USAGE & FEATURE FLAGS (KILL SWITCH) ─── */}
      {activeTab === 'usage' && (
        <div className="space-y-6">
          {/* Global Generation Kill Switch & Toggles Card */}
          <div className="p-6 rounded-3xl bg-surface border border-border shadow-xl space-y-4">
            <div className="flex items-center justify-between border-b border-border pb-4">
              <div>
                <h3 className="text-base font-extrabold text-text flex items-center gap-2">
                  <Power className="h-5 w-5 text-danger" />
                  <span>Global Kill Switch &amp; Feature Toggles</span>
                </h3>
                <p className="text-xs text-muted mt-0.5">
                  Control generation capabilities globally or selectively toggle features off during provider incidents.
                </p>
              </div>

              <button
                onClick={() => handleToggleFlag('global_kill_switch')}
                disabled={savingFlags}
                className={`px-4 py-2 rounded-xl text-xs font-black uppercase tracking-wider transition ${featureFlags.global_kill_switch
                  ? 'bg-danger text-white shadow-lg shadow-danger/30'
                  : 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/40 hover:bg-emerald-500/30'
                  }`}
              >
                {featureFlags.global_kill_switch ? 'KILL SWITCH ACTIVE' : 'SYSTEM OPERATIONAL'}
              </button>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3 pt-2">
              {[
                { key: 'image_generation', label: 'Image Generation' },
                { key: 'video_generation', label: 'Video Generation' },
                { key: 'session_generation', label: 'Session Assistant' },
                { key: 'autopilot_posting', label: 'Autopilot Publishing' },
                { key: 'website_scanner', label: 'Website Scanner' },
              ].map(f => (
                <button
                  key={f.key}
                  onClick={() => handleToggleFlag(f.key)}
                  disabled={savingFlags}
                  className={`p-3.5 rounded-2xl border text-left flex flex-col justify-between h-24 transition ${featureFlags[f.key]
                    ? 'bg-surface-secondary border-primary/40 text-text'
                    : 'bg-danger/10 border-danger/40 text-danger opacity-70'
                    }`}
                >
                  <span className="text-xs font-bold">{f.label}</span>
                  <span className={`text-[10px] font-black uppercase ${featureFlags[f.key] ? 'text-emerald-400' : 'text-danger'}`}>
                    {featureFlags[f.key] ? 'Enabled' : 'Disabled'}
                  </span>
                </button>
              ))}
            </div>
          </div>

          {/* Abuse Flags Feed */}
          {usageReport?.flagged_users?.length > 0 && (
            <div className="p-6 rounded-3xl bg-danger/10 border border-danger/30 shadow-xl space-y-3">
              <h3 className="text-sm font-extrabold text-danger flex items-center gap-2">
                <AlertTriangle className="h-4 w-4 text-danger" />
                <span>Abuse &amp; Anomaly Alerts ({usageReport.flagged_count})</span>
              </h3>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {usageReport.flagged_users.map((fu: any) => (
                  <div key={fu.user_id} className="p-3.5 rounded-2xl bg-surface border border-danger/30 space-y-1.5">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-extrabold text-text">{fu.email}</span>
                      <span className="text-[10px] font-mono font-bold text-accent">${fu.total_cost}</span>
                    </div>
                    {fu.flags.map((fl: any, idx: number) => (
                      <p key={idx} className="text-[11px] text-danger font-medium leading-relaxed">
                        • {fl.message}
                      </p>
                    ))}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* ─── TAB 3b: AI CREDENTIALS & MODELS ─── */}
      {activeTab === 'credentials' && (
        <div className="space-y-6">
          {/* Header Card */}
          <div className="p-6 rounded-3xl bg-surface border border-border shadow-xl space-y-4">
            <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <div className="h-8 w-8 rounded-xl bg-primary/20 border border-primary/40 flex items-center justify-center text-primary-light">
                    <KeyRound className="h-4 w-4" />
                  </div>
                  <h2 className="text-lg font-extrabold text-text">AI Credentials &amp; Model Engine</h2>
                </div>
                <p className="text-xs text-muted max-w-2xl leading-relaxed">
                  Manage your Google Gemini API key and AI models safely. Stored in the encrypted platform database
                  (<code className="font-mono text-primary-light">SystemSetting</code>) so credentials persist reliably across server restarts and updates.
                </p>
              </div>

              {/* Status Badge */}
              <div className="flex items-center gap-2">
                {loadingAiCreds ? (
                  <span className="text-xs text-muted flex items-center gap-1.5">
                    <RefreshCw className="h-3 w-3 animate-spin text-muted" /> Loading...
                  </span>
                ) : aiCreds?.has_api_key ? (
                  <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-bold bg-emerald-500/10 border border-emerald-500/30 text-emerald-400">
                    <Check className="h-3.5 w-3.5" />
                    Key Active ({aiCreds.source === 'database' ? 'Database-backed' : 'Environment fallback'})
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-bold bg-danger/10 border border-danger/30 text-danger">
                    <AlertTriangle className="h-3.5 w-3.5" />
                    No API Key Set
                  </span>
                )}
              </div>
            </div>

            {aiCreds?.updated_at && (
              <div className="text-[11px] text-muted flex items-center gap-2 border-t border-border pt-3">
                <Lock className="h-3.5 w-3.5 text-muted" />
                <span>Last updated by <strong className="text-text">{aiCreds.updated_by || 'Admin'}</strong> on {new Date(aiCreds.updated_at).toLocaleString()}</span>
              </div>
            )}
          </div>

          {/* Form Card */}
          <div className="p-6 rounded-3xl bg-surface border border-border shadow-xl space-y-6">
            {/* 1. API Key Input */}
            <div className="space-y-2">
              <label className="text-xs font-bold text-text uppercase tracking-wider flex items-center justify-between">
                <span>Google Gemini API Key</span>
                {aiCreds?.gemini_api_key_masked && (
                  <span className="text-[11px] font-mono text-muted lowercase tracking-normal">
                    Current Active: <span className="text-primary-light font-bold">{aiCreds.gemini_api_key_masked}</span>
                  </span>
                )}
              </label>
              <div className="relative">
                <input
                  type={showApiKey ? 'text' : 'password'}
                  value={apiKeyInput}
                  onChange={(e) => setApiKeyInput(e.target.value)}
                  placeholder={
                    aiCreds?.gemini_api_key_masked
                      ? `Saved key: ${aiCreds.gemini_api_key_masked} (Type new key to change)`
                      : 'Paste your Gemini API key (AIzaSy...)'
                  }
                  className="w-full bg-background border border-border rounded-xl px-4 py-3 text-xs font-mono text-text placeholder:text-muted/60 focus:outline-none focus:border-primary pr-12 transition-all"
                />
                <button
                  type="button"
                  onClick={() => setShowApiKey(!showApiKey)}
                  className="absolute right-3.5 top-1/2 -translate-y-1/2 text-muted hover:text-text p-1 transition-colors"
                  title={showApiKey ? 'Hide API Key' : 'Show API Key'}
                >
                  {showApiKey ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
              <p className="text-[11px] text-muted leading-relaxed">
                To retain your existing saved key, leave this field blank. Entering a new key will overwrite the saved key in the database and immediately activate across all workers.
              </p>
            </div>

            {/* 2. Text Model Selector */}
            <div className="space-y-2">
              <label className="text-xs font-bold text-text uppercase tracking-wider flex items-center gap-1.5">
                <Sparkles className="h-3.5 w-3.5 text-primary-light" />
                <span>Text Strategy &amp; Copywriting Model (Gemini)</span>
              </label>
              <select
                value={
                  ['models/gemini-2.5-flash', 'models/gemini-2.0-flash', 'models/gemini-1.5-flash', 'models/gemini-2.5-pro'].includes(selectedGeminiModel)
                    ? selectedGeminiModel
                    : 'custom'
                }
                onChange={(e) => {
                  const val = e.target.value
                  if (val === 'custom') {
                    setCustomGeminiModel(selectedGeminiModel)
                    setSelectedGeminiModel('custom')
                  } else {
                    setSelectedGeminiModel(val)
                  }
                }}
                className="w-full bg-background border border-border rounded-xl px-4 py-3 text-xs font-bold text-text focus:outline-none focus:border-primary transition-all"
              >
                <option value="models/gemini-2.5-flash">models/gemini-2.5-flash — Gemini 2.5 Flash (Recommended: Ultra-fast, high intelligence)</option>
                <option value="models/gemini-2.0-flash">models/gemini-2.0-flash — Gemini 2.0 Flash (Next-gen multimodal)</option>
                <option value="models/gemini-1.5-flash">models/gemini-1.5-flash — Gemini 1.5 Flash (Legacy standard)</option>
                <option value="models/gemini-2.5-pro">models/gemini-2.5-pro — Gemini 2.5 Pro (Complex reasoning &amp; strategy)</option>
                <option value="custom">Custom text model ID...</option>
              </select>

              {selectedGeminiModel === 'custom' && (
                <input
                  type="text"
                  value={customGeminiModel}
                  onChange={(e) => setCustomGeminiModel(e.target.value)}
                  placeholder="e.g. models/gemini-2.5-flash or custom tuned model"
                  className="w-full bg-background border border-border rounded-xl px-4 py-2.5 text-xs font-mono text-text placeholder:text-muted/60 focus:outline-none focus:border-primary mt-2"
                />
              )}
            </div>

            {/* 3. Image Model Selector */}
            <div className="space-y-2">
              <label className="text-xs font-bold text-text uppercase tracking-wider flex items-center gap-1.5">
                <Radar className="h-3.5 w-3.5 text-primary-light" />
                <span>Visual / Background Generation Model (Nano Banana / Imagen)</span>
              </label>
              <select
                value={
                  ['models/gemini-nano-banana-2.1', 'gemini-nano-banana-2.1', 'models/imagen-3.0-generate-002'].includes(selectedImageModel)
                    ? selectedImageModel
                    : 'custom'
                }
                onChange={(e) => {
                  const val = e.target.value
                  if (val === 'custom') {
                    setCustomImageModel(selectedImageModel)
                    setSelectedImageModel('custom')
                  } else {
                    setSelectedImageModel(val)
                  }
                }}
                className="w-full bg-background border border-border rounded-xl px-4 py-3 text-xs font-bold text-text focus:outline-none focus:border-primary transition-all"
              >
                <option value="models/gemini-nano-banana-2.1">models/gemini-nano-banana-2.1 — Nano Banana 2.1 (Recommended: Native Brandflux backgrounds)</option>
                <option value="gemini-nano-banana-2.1">gemini-nano-banana-2.1 — Nano Banana 2.1 (Shorthand alias)</option>
                <option value="models/imagen-3.0-generate-002">models/imagen-3.0-generate-002 — Google Imagen 3 (High quality photorealism)</option>
                <option value="custom">Custom image model ID...</option>
              </select>

              {selectedImageModel === 'custom' && (
                <input
                  type="text"
                  value={customImageModel}
                  onChange={(e) => setCustomImageModel(e.target.value)}
                  placeholder="e.g. models/gemini-nano-banana-2.1"
                  className="w-full bg-background border border-border rounded-xl px-4 py-2.5 text-xs font-mono text-text placeholder:text-muted/60 focus:outline-none focus:border-primary mt-2"
                />
              )}
            </div>

            {/* Test Connection Results Card */}
            {aiTestResult && (
              <div
                className={`p-4 rounded-2xl border transition-all ${aiTestResult.status === 'pass'
                  ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-300'
                  : 'bg-danger/10 border-danger/30 text-danger'
                  }`}
              >
                <div className="flex items-center gap-2 mb-2">
                  {aiTestResult.status === 'pass' ? (
                    <Check className="h-4 w-4 text-emerald-400 shrink-0" />
                  ) : (
                    <AlertTriangle className="h-4 w-4 text-danger shrink-0" />
                  )}
                  <span className="text-xs font-extrabold uppercase tracking-wide">
                    {aiTestResult.status === 'pass' ? 'Live Validation Succeeded' : 'Live Validation Failed'}
                  </span>
                </div>
                <p className="text-xs leading-relaxed mb-3">
                  {aiTestResult.message}
                </p>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs border-t border-border/40 pt-3">
                  <div className="p-2.5 rounded-xl bg-background/50 border border-border/40">
                    <span className="text-[10px] font-bold uppercase text-muted block">Text Model Check</span>
                    <div className="flex items-center justify-between mt-1">
                      <span className="font-mono text-text">{aiTestResult.text_model?.model || 'Gemini'}</span>
                      <span
                        className={`text-[10px] font-extrabold px-2 py-0.5 rounded ${aiTestResult.text_model?.status === 'pass'
                          ? 'bg-emerald-500/20 text-emerald-400'
                          : 'bg-danger/20 text-danger'
                          }`}
                      >
                        {aiTestResult.text_model?.status === 'pass'
                          ? `PASS (${aiTestResult.text_model.latency_ms}ms)`
                          : 'FAIL'}
                      </span>
                    </div>
                    {aiTestResult.text_model?.error && (
                      <p className="text-[10px] text-danger mt-1 leading-snug">{aiTestResult.text_model.error}</p>
                    )}
                  </div>

                  <div className="p-2.5 rounded-xl bg-background/50 border border-border/40">
                    <span className="text-[10px] font-bold uppercase text-muted block">Image Model Check</span>
                    <div className="flex items-center justify-between mt-1">
                      <span className="font-mono text-text">{aiTestResult.image_model?.model || 'Nano Banana'}</span>
                      <span
                        className={`text-[10px] font-extrabold px-2 py-0.5 rounded ${aiTestResult.image_model?.status === 'pass'
                          ? 'bg-emerald-500/20 text-emerald-400'
                          : 'bg-danger/20 text-danger'
                          }`}
                      >
                        {aiTestResult.image_model?.status === 'pass'
                          ? `PASS (${aiTestResult.image_model.latency_ms}ms)`
                          : 'FAIL'}
                      </span>
                    </div>
                    {aiTestResult.image_model?.error && (
                      <p className="text-[10px] text-danger mt-1 leading-snug">{aiTestResult.image_model.error}</p>
                    )}
                  </div>
                </div>
              </div>
            )}

            {/* Buttons Bar */}
            <div className="flex flex-col sm:flex-row items-center justify-end gap-3 pt-2">
              <button
                type="button"
                onClick={handleTestAICredentials}
                disabled={testingAiCreds || savingAiCreds}
                className="w-full sm:w-auto px-5 py-2.5 rounded-xl bg-surface-secondary border border-border text-xs font-bold text-text hover:bg-surface-secondary/80 flex items-center justify-center gap-2 transition-all disabled:opacity-50"
              >
                {testingAiCreds ? (
                  <>
                    <RefreshCw className="h-3.5 w-3.5 animate-spin text-primary-light" />
                    <span>Testing Connection...</span>
                  </>
                ) : (
                  <>
                    <Play className="h-3.5 w-3.5 text-primary-light" />
                    <span>Test Connection</span>
                  </>
                )}
              </button>

              <button
                type="button"
                onClick={handleSaveAICredentials}
                disabled={savingAiCreds || testingAiCreds}
                className="w-full sm:w-auto px-6 py-2.5 rounded-xl bg-primary text-black font-extrabold text-xs hover:bg-primary-light flex items-center justify-center gap-2 transition-all shadow-md shadow-primary/20 disabled:opacity-50"
              >
                {savingAiCreds ? (
                  <>
                    <RefreshCw className="h-3.5 w-3.5 animate-spin text-black" />
                    <span>Saving to Database...</span>
                  </>
                ) : (
                  <>
                    <Check className="h-3.5 w-3.5 text-black" />
                    <span>Save Configuration</span>
                  </>
                )}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ─── TAB: PAYMENT APPROVALS ─── */}
      {activeTab === 'approvals' && <AdminPaymentApprovalsTab />}

      {/* ─── TAB: BANK TRANSFER DETAILS ─── */}
      {activeTab === 'bank' && <AdminBankDetailsTab />}

      {/* ─── TAB: SMTP CONFIGURATION & TEST ─── */}
      {activeTab === 'smtp' && <AdminSMTPSettingsTab onNavigateToEmails={() => setActiveTab('emails')} />}

      {/* ─── TAB 6: PLANS & LIMITS EDITOR ─── */}
      {activeTab === 'plans' && (
        <div className="space-y-6">
          <div className="p-6 rounded-3xl bg-surface border border-border shadow-xl space-y-4">
            <div className="flex items-center justify-between border-b border-border pb-4">
              <div>
                <h3 className="text-sm font-extrabold text-text flex items-center gap-2">
                  <Layers className="h-4 w-4 text-primary-light" />
                  <span>Configurable Subscription Tiers &amp; Limits</span>
                </h3>
                <p className="text-xs text-muted mt-0.5">
                  Update customer quotas dynamically without redeploying backend code.
                </p>
              </div>

              <button
                onClick={handleSavePlans}
                disabled={savingPlans}
                className="px-5 py-2.5 bg-accent hover:bg-accent-hover text-black font-extrabold text-xs rounded-xl transition disabled:opacity-50"
              >
                {savingPlans ? 'Saving...' : 'Save Plan Changes'}
              </button>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 pt-2">
              {plansConfig && Object.keys(plansConfig)
                .sort((a, b) => (plansConfig[a]?.sort_order ?? 99) - (plansConfig[b]?.sort_order ?? 99))
                .map(planKey => {
                  const plan = plansConfig[planKey]
                  const ALL_PLATFORMS = [
                    { id: 'facebook', label: 'Facebook' },
                    { id: 'instagram', label: 'Instagram' },
                    { id: 'linkedin', label: 'LinkedIn' },
                    { id: 'twitter', label: 'X (Twitter)' },
                    { id: 'tiktok', label: 'TikTok' },
                  ]
                  const ALL_RESOLUTIONS = ['1K', '2K', '4K']
                  const currentPlatforms: string[] = Array.isArray(plan.allowed_platforms)
                    ? plan.allowed_platforms
                    : (plan.x_allowed ? ['facebook', 'instagram', 'linkedin', 'twitter', 'tiktok'] : ['facebook', 'instagram', 'linkedin'])
                  const currentResolutions: string[] = Array.isArray(plan.supported_resolutions)
                    ? plan.supported_resolutions
                    : ['1K', '2K', '4K']

                  const togglePlanPlatform = (platId: string) => {
                    const next = currentPlatforms.includes(platId)
                      ? currentPlatforms.filter(x => x !== platId)
                      : [...currentPlatforms, platId]
                    setPlansConfig({
                      ...plansConfig,
                      [planKey]: {
                        ...plan,
                        allowed_platforms: next,
                        platforms_limit: next.length,
                        x_allowed: next.includes('twitter'),
                      }
                    })
                  }

                  const togglePlanResolution = (resKey: string) => {
                    const next = currentResolutions.includes(resKey)
                      ? (currentResolutions.length > 1 ? currentResolutions.filter(x => x !== resKey) : currentResolutions)
                      : [...currentResolutions, resKey]
                    setPlansConfig({
                      ...plansConfig,
                      [planKey]: {
                        ...plan,
                        supported_resolutions: next
                      }
                    })
                  }

                  return (
                    <div key={planKey} className="p-4 rounded-2xl bg-surface-secondary border border-border space-y-3">
                      <div className="flex items-center justify-between gap-2">
                        <input
                          type="text"
                          value={plan.label || plan.name || planKey}
                          onChange={e => setPlansConfig({
                            ...plansConfig,
                            [planKey]: { ...plan, label: e.target.value, name: e.target.value }
                          })}
                          className="w-full bg-surface border border-border rounded-lg px-2 py-1 text-xs font-extrabold text-primary-light uppercase tracking-wider"
                          title="Plan Display Name (shown on Welcome & Pricing pages)"
                        />
                        <span className="text-[9px] px-1.5 py-0.5 rounded bg-surface border border-border text-muted font-mono uppercase shrink-0">
                          {planKey}
                        </span>
                      </div>

                      <div className="space-y-1">
                        <label className="text-[9px] font-bold text-muted uppercase">Short Description</label>
                        <input
                          type="text"
                          value={plan.description || ''}
                          onChange={e => setPlansConfig({
                            ...plansConfig,
                            [planKey]: { ...plan, description: e.target.value }
                          })}
                          placeholder="Short plan subtitle..."
                          className="w-full bg-surface border border-border rounded-xl px-2.5 py-1.5 text-[11px] text-text"
                        />
                      </div>

                      <label className="flex items-center gap-2 cursor-pointer pt-0.5">
                        <input
                          type="checkbox"
                          checked={Boolean(plan.is_custom_pricing)}
                          onChange={e => setPlansConfig({
                            ...plansConfig,
                            [planKey]: {
                              ...plan,
                              is_custom_pricing: e.target.checked,
                              price_local: e.target.checked ? (plan.price_local || 'Negotiable') : ''
                            }
                          })}
                          className="h-3.5 w-3.5 rounded accent-accent"
                        />
                        <span className="text-[10px] font-bold text-text">Negotiable / Contact Us Pricing</span>
                      </label>

                      {plan.is_custom_pricing ? (
                        <div className="grid grid-cols-1 gap-2 text-xs">
                          <div className="space-y-1">
                            <label className="text-[9px] font-bold text-muted uppercase">Custom Price Label</label>
                            <input
                              type="text"
                              value={plan.price_local || 'Negotiable'}
                              onChange={e => setPlansConfig({
                                ...plansConfig,
                                [planKey]: { ...plan, price_local: e.target.value }
                              })}
                              placeholder="Negotiable"
                              className="w-full bg-surface border border-border rounded-xl px-2.5 py-1.5 text-xs font-bold text-accent"
                            />
                          </div>
                          <div className="space-y-1">
                            <label className="text-[9px] font-bold text-muted uppercase">Contact CTA Link / Email</label>
                            <input
                              type="text"
                              value={plan.contact_url || ''}
                              onChange={e => setPlansConfig({
                                ...plansConfig,
                                [planKey]: { ...plan, contact_url: e.target.value }
                              })}
                              placeholder="mailto:info@tntinnov.com"
                              className="w-full bg-surface border border-border rounded-xl px-2.5 py-1.5 text-[11px] text-text"
                            />
                          </div>
                        </div>
                      ) : (
                        <div className="grid grid-cols-2 gap-2 text-xs">
                          <div className="space-y-1">
                            <label className="text-[9px] font-bold text-muted uppercase">Price ($/mo)</label>
                            <input
                              type="number"
                              value={plan.price ?? plan.price_usd ?? 0}
                              onChange={e => setPlansConfig({
                                ...plansConfig,
                                [planKey]: { ...plan, price: parseInt(e.target.value) || 0, price_usd: parseInt(e.target.value) || 0 }
                              })}
                              className="w-full bg-surface border border-border rounded-xl px-2.5 py-1.5 text-xs font-bold text-text"
                            />
                          </div>

                          <div className="space-y-1">
                            <label className="text-[9px] font-bold text-muted uppercase">Annual ($/yr)</label>
                            <input
                              type="number"
                              value={plan.price_annual_usd ?? 0}
                              onChange={e => setPlansConfig({
                                ...plansConfig,
                                [planKey]: { ...plan, price_annual_usd: parseInt(e.target.value) || 0 }
                              })}
                              className="w-full bg-surface border border-border rounded-xl px-2.5 py-1.5 text-xs font-bold text-text"
                            />
                          </div>
                        </div>
                      )}

                      <div className="grid grid-cols-2 gap-2 text-xs">
                        <div className="space-y-1">
                          <label className="text-[9px] font-bold text-muted uppercase">Monthly Credits</label>
                          <input
                            type="number"
                            value={plan.credits ?? 300}
                            onChange={e => setPlansConfig({
                              ...plansConfig,
                              [planKey]: { ...plan, credits: parseInt(e.target.value) || 0 }
                            })}
                            className="w-full bg-surface border border-border rounded-xl px-2.5 py-1.5 text-xs font-bold text-text"
                          />
                        </div>

                        <div className="space-y-1">
                          <label className="text-[9px] font-bold text-muted uppercase">Active Companies</label>
                          <input
                            type="number"
                            min={1}
                            value={plan.brands_limit ?? 1}
                            onChange={e => setPlansConfig({
                              ...plansConfig,
                              [planKey]: { ...plan, brands_limit: Math.max(1, parseInt(e.target.value) || 1) }
                            })}
                            className="w-full bg-surface border border-border rounded-xl px-2.5 py-1.5 text-xs font-bold text-text"
                          />
                        </div>
                      </div>

                      <div className="grid grid-cols-2 gap-2 text-xs">
                        <div className="space-y-1">
                          <label className="text-[9px] font-bold text-muted uppercase">Re-roll Pool</label>
                          <input
                            type="number"
                            value={plan.reroll_pool ?? 30}
                            onChange={e => setPlansConfig({
                              ...plansConfig,
                              [planKey]: { ...plan, reroll_pool: parseInt(e.target.value) || 0 }
                            })}
                            className="w-full bg-surface border border-border rounded-xl px-2.5 py-1.5 text-xs font-bold text-text"
                          />
                        </div>

                        <div className="space-y-1">
                          <label className="text-[9px] font-bold text-muted uppercase">Daily Cap</label>
                          <input
                            type="number"
                            value={plan.daily_generation_cap ?? 25}
                            onChange={e => setPlansConfig({
                              ...plansConfig,
                              [planKey]: { ...plan, daily_generation_cap: parseInt(e.target.value) || 1 }
                            })}
                            className="w-full bg-surface border border-border rounded-xl px-2.5 py-1.5 text-xs font-bold text-text"
                          />
                        </div>
                      </div>

                      {/* Supported Social Platforms */}
                      <div className="pt-2 border-t border-border space-y-1.5 text-xs">
                        <label className="text-[9px] font-bold text-muted uppercase block">
                          Supported Platforms ({currentPlatforms.length})
                        </label>
                        <div className="flex flex-wrap gap-1.5">
                          {ALL_PLATFORMS.map(plat => {
                            const enabled = currentPlatforms.includes(plat.id)
                            return (
                              <button
                                key={plat.id}
                                type="button"
                                onClick={() => togglePlanPlatform(plat.id)}
                                className={`px-2 py-1 rounded-lg text-[10px] font-bold border transition ${enabled
                                  ? 'bg-emerald-500/20 border-emerald-500/40 text-emerald-300'
                                  : 'bg-surface border-border text-muted line-through opacity-70'
                                  }`}
                              >
                                {plat.label}
                              </button>
                            )
                          })}
                        </div>
                      </div>

                      {/* Supported Image Resolutions */}
                      <div className="pt-1 space-y-1.5 text-xs">
                        <label className="text-[9px] font-bold text-muted uppercase block">
                          Image Resolutions (1K=1cr, 2K=2cr, 4K=4cr)
                        </label>
                        <div className="flex items-center gap-1.5">
                          {ALL_RESOLUTIONS.map(resKey => {
                            const enabled = currentResolutions.includes(resKey)
                            return (
                              <button
                                key={resKey}
                                type="button"
                                onClick={() => togglePlanResolution(resKey)}
                                className={`px-2.5 py-1 rounded-lg text-[10px] font-extrabold border transition ${enabled
                                  ? 'bg-primary/20 border-primary/40 text-primary-light'
                                  : 'bg-surface border-border text-muted opacity-60'
                                  }`}
                              >
                                {resKey}
                              </button>
                            )
                          })}
                        </div>
                      </div>

                      <div className="pt-2 border-t border-border space-y-2 text-xs">
                        <div className="flex items-center justify-between">
                          <label className="text-[9px] font-bold text-muted uppercase">Max Approvers</label>
                          <input
                            type="number"
                            value={plan.max_approvers ?? 1}
                            onChange={e => setPlansConfig({
                              ...plansConfig,
                              [planKey]: { ...plan, max_approvers: parseInt(e.target.value) || 1 }
                            })}
                            className="w-16 bg-surface border border-border rounded-lg px-2 py-1 text-[10px] font-bold text-text text-right"
                          />
                        </div>

                        <label className="flex items-center gap-2 cursor-pointer">
                          <input
                            type="checkbox"
                            checked={plan.is_active !== false}
                            onChange={e => setPlansConfig({
                              ...plansConfig,
                              [planKey]: { ...plan, is_active: e.target.checked }
                            })}
                            className="h-3.5 w-3.5 rounded accent-accent"
                          />
                          <span className="text-[10px] font-bold text-text">Show on Pricing &amp; Welcome Pages</span>
                        </label>

                        <div className="space-y-1 pt-1">
                          <label className="text-[9px] font-bold text-muted uppercase">Plan Features (1 per line)</label>
                          <textarea
                            rows={4}
                            value={(plan.features || []).join('\n')}
                            onChange={e => setPlansConfig({
                              ...plansConfig,
                              [planKey]: {
                                ...plan,
                                features: e.target.value.split('\n').map((s: string) => s.trim()).filter(Boolean)
                              }
                            })}
                            placeholder="300 Monthly Credits (1K=1, 2K=2, 4K=4)&#10;1 Active Registered Company"
                            className="w-full bg-surface border border-border rounded-xl px-2.5 py-1.5 text-[11px] text-text leading-relaxed resize-y"
                          />
                        </div>
                      </div>
                    </div>
                  )
                })}
            </div>
          </div>
        </div>
      )}

      {/* ─── TAB 7: AUDIT LOGS ─── */}
      {activeTab === 'audit' && (
        <div className="p-6 rounded-3xl bg-surface border border-border shadow-xl space-y-4">
          <div className="flex flex-col sm:flex-row items-center justify-between gap-3 border-b border-border pb-4">
            <div>
              <h3 className="text-sm font-extrabold text-text flex items-center gap-2">
                <FileText className="h-4 w-4 text-primary-light" />
                <span>Administrative Audit Trail ({totalAuditCount})</span>
              </h3>
              <p className="text-xs text-muted mt-0.5">
                Immutable record of every administrative action, user suspension, and limit adjustment.
              </p>
            </div>

            <div className="flex items-center gap-2">
              <input
                type="text"
                placeholder="Search admin or target..."
                value={auditSearch}
                onChange={e => setAuditSearch(e.target.value)}
                onKeyDown={e => e.key === 'Enter' && fetchAuditLogs()}
                className="px-3 py-1.5 bg-surface-secondary border border-border rounded-xl text-xs text-text focus:outline-none"
              />
              <button
                onClick={fetchAuditLogs}
                className="p-2 bg-surface-secondary hover:bg-surface-hover border border-border rounded-xl text-text"
              >
                <RefreshCw className="h-4 w-4" />
              </button>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-border text-muted uppercase text-[10px] tracking-wider font-extrabold">
                  <th className="py-2.5 px-3">Timestamp</th>
                  <th className="py-2.5 px-3">Admin</th>
                  <th className="py-2.5 px-3">Action</th>
                  <th className="py-2.5 px-3">Target</th>
                  <th className="py-2.5 px-3">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {auditLogs.map(l => (
                  <tr key={l.id} className="hover:bg-surface-secondary/50 transition">
                    <td className="py-2.5 px-3 text-muted font-mono">{new Date(l.created_at).toLocaleString()}</td>
                    <td className="py-2.5 px-3 font-bold text-text">{l.admin_email}</td>
                    <td className="py-2.5 px-3">
                      <span className="px-2 py-0.5 rounded font-mono font-bold text-[10px] bg-primary/20 text-primary-light border border-primary/30">
                        {l.action}
                      </span>
                    </td>
                    <td className="py-2.5 px-3 font-semibold text-text">{l.target_email || l.target_id || '-'}</td>
                    <td className="py-2.5 px-3 text-muted font-mono text-[11px] truncate max-w-xs">
                      {JSON.stringify(l.details || {})}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* ─── TAB 8: SYSTEM HEALTH ─── */}
      {activeTab === 'health' && (
        <div className="space-y-6">
          {/* Header & Controls */}
          <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 p-6 rounded-3xl bg-surface border border-border shadow-xl">
            <div className="space-y-1">
              <h2 className="text-lg font-extrabold text-text flex items-center gap-2">
                <Cpu className="h-5 w-5 text-primary-light" />
                <span>Platform System Health &amp; Telemetry</span>
              </h2>
              <p className="text-xs text-muted max-w-2xl leading-relaxed">
                Live monitoring of database connectivity, background job queue, storage footprint, and AI generation error rates over rolling 24-hour windows.
              </p>
            </div>

            <div className="flex items-center gap-3">
              {systemHealth?.checked_at && (
                <span className="text-[11px] text-muted font-mono hidden sm:inline-block">
                  Checked {new Date(systemHealth.checked_at).toLocaleTimeString()}
                </span>
              )}
              <button
                type="button"
                onClick={fetchHealth}
                disabled={loadingHealth}
                className="px-4 py-2 rounded-xl bg-surface-secondary border border-border text-xs font-bold text-text hover:bg-surface-secondary/80 flex items-center gap-1.5 transition"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${loadingHealth ? 'animate-spin text-primary-light' : 'text-muted'}`} />
                <span>Refresh Metrics</span>
              </button>
            </div>
          </div>

          {/* Diagnostic Alert Box when DEGRADED */}
          {systemHealth?.status === 'degraded' && (
            <div className="p-5 rounded-3xl bg-danger/10 border border-danger/30 text-text space-y-2">
              <div className="flex items-center gap-2 text-danger font-extrabold text-xs uppercase tracking-wide">
                <AlertTriangle className="h-4 w-4 text-danger shrink-0" />
                <span>Why is Status Marked as &ldquo;DEGRADED&rdquo;?</span>
              </div>
              <p className="text-xs text-muted leading-relaxed">
                The platform monitors AI generation success vs failure rates across all users over the last 24 hours.
                Because the Google API key encountered <strong className="text-danger">401 Unauthenticated errors</strong> earlier today,
                the rolling 24-hour error rate is currently at <strong className="text-danger font-mono">{systemHealth.generation_error_rate_24h}</strong> (threshold is &lt;25%).
              </p>
              <p className="text-[11px] text-muted">
                ✅ <strong>Next Step:</strong> Once you update and save a valid API key in the <strong className="text-primary-light">AI &amp; Models</strong> tab and run generations, successful calls will lower this failure rate and status will automatically switch back to <strong className="text-emerald-400">HEALTHY</strong>.
              </p>
            </div>
          )}

          {/* KPI Metrics Grid */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="p-5 rounded-2xl bg-surface border border-border shadow-sm">
              <span className="text-xs font-bold text-muted uppercase">Overall Status</span>
              <p className={`text-2xl font-black uppercase mt-1 ${systemHealth?.status === 'healthy' ? 'text-emerald-400' : 'text-danger'}`}>
                {systemHealth?.status || 'Unknown'}
              </p>
              <span className="text-[11px] text-muted mt-1 block">
                {systemHealth?.status === 'healthy' ? 'All systems nominal' : 'High 24h AI error rate'}
              </span>
            </div>

            <div className="p-5 rounded-2xl bg-surface border border-border shadow-sm">
              <span className="text-xs font-bold text-muted uppercase">Database Latency</span>
              <p className="text-2xl font-black text-emerald-400 mt-1 capitalize">{systemHealth?.database || 'OK'}</p>
              <span className="text-[11px] text-muted mt-1 block">SQLite connection active</span>
            </div>

            <div className="p-5 rounded-2xl bg-surface border border-border shadow-sm">
              <span className="text-xs font-bold text-muted uppercase">Queue Length</span>
              <p className="text-2xl font-black text-primary-light mt-1">{systemHealth?.active_queue_length || 0}</p>
              <span className="text-[11px] text-muted mt-1 block">Pending scheduled posts</span>
            </div>

            <div className="p-5 rounded-2xl bg-surface border border-border shadow-sm">
              <span className="text-xs font-bold text-muted uppercase">Storage Used</span>
              <p className="text-2xl font-black text-accent mt-1">{systemHealth?.storage_used_mb || 0} MB</p>
              <span className="text-[11px] text-muted mt-1 block">Rendered images &amp; assets</span>
            </div>

            <div className="p-5 rounded-2xl bg-surface border border-border shadow-sm">
              <span className="text-xs font-bold text-muted uppercase">AI Error Rate (24h)</span>
              <p className={`text-2xl font-black font-mono mt-1 ${parseFloat(systemHealth?.generation_error_rate_24h || '0') > 25 ? 'text-danger' : 'text-emerald-400'}`}>
                {systemHealth?.generation_error_rate_24h || '0.0%'}
              </p>
              <span className="text-[11px] text-muted mt-1 block">Failed / total generation requests</span>
            </div>

            <div className="p-5 rounded-2xl bg-surface border border-border shadow-sm">
              <span className="text-xs font-bold text-muted uppercase">Failed Jobs (24h)</span>
              <p className="text-2xl font-black text-text mt-1">{systemHealth?.failed_jobs_24h || 0}</p>
              <span className="text-[11px] text-muted mt-1 block">Scheduler publishing errors</span>
            </div>

            <div className="p-5 rounded-2xl bg-surface border border-border shadow-sm">
              <span className="text-xs font-bold text-muted uppercase">Scheduler Engine</span>
              <p className="text-2xl font-black text-emerald-400 mt-1 capitalize">{systemHealth?.scheduler_status || 'Running'}</p>
              <span className="text-[11px] text-muted mt-1 block">APScheduler background daemon</span>
            </div>

            <div className="p-5 rounded-2xl bg-surface border border-border shadow-sm">
              <span className="text-xs font-bold text-muted uppercase">Gemini AI Key</span>
              <p className="text-2xl font-black text-primary-light mt-1">
                {systemHealth?.gemini_api_configured ? 'Configured' : 'Missing'}
              </p>
              <span className="text-[11px] text-muted mt-1 block">Managed via database</span>
            </div>
          </div>
        </div>
      )}

      {/* ─── TAB 9: ADMIN TEAM ─── */}
      {activeTab === 'admins' && (
        <div className="space-y-6">
          {/* Create Admin Form */}
          <div className="p-6 rounded-3xl bg-surface border border-border shadow-xl space-y-4">
            <h3 className="text-sm font-extrabold text-text flex items-center gap-2">
              <Plus className="h-4 w-4 text-primary-light" />
              <span>Add Administrator Account</span>
            </h3>

            <form onSubmit={handleCreateAdmin} autoComplete="off" className="grid grid-cols-1 sm:grid-cols-4 gap-3 text-xs">
              <input
                type="email"
                placeholder="Admin Email"
                required
                autoComplete="off"
                value={newAdminEmail}
                onChange={e => setNewAdminEmail(e.target.value)}
                className="px-3.5 py-2.5 rounded-xl bg-surface-secondary border border-border text-text"
              />
              <input
                type="password"
                placeholder="Password"
                required
                autoComplete="new-password"
                value={newAdminPassword}
                onChange={e => setNewAdminPassword(e.target.value)}
                className="px-3.5 py-2.5 rounded-xl bg-surface-secondary border border-border text-text"
              />
              <select
                value={newAdminRole}
                onChange={e => setNewAdminRole(e.target.value)}
                className="px-3.5 py-2.5 rounded-xl bg-surface-secondary border border-border text-text font-bold"
              >
                <option value="support_admin">Support Admin (Read-Only)</option>
                <option value="admin">Full Admin (Write &amp; Mutate)</option>
              </select>
              <button
                type="submit"
                disabled={creatingAdmin}
                className="px-5 py-2.5 bg-accent hover:bg-accent-hover text-black font-extrabold rounded-xl transition disabled:opacity-50"
              >
                {creatingAdmin ? 'Creating...' : 'Create Account'}
              </button>
            </form>
          </div>

          {/* Admin Team Table */}
          <div className="p-6 rounded-3xl bg-surface border border-border shadow-xl space-y-4">
            <h3 className="text-sm font-extrabold text-text">Authorized Admin Team</h3>
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-border text-muted uppercase text-[10px] tracking-wider font-extrabold">
                  <th className="py-2.5 px-3">Email</th>
                  <th className="py-2.5 px-3">Full Name</th>
                  <th className="py-2.5 px-3">Role</th>
                  <th className="py-2.5 px-3">Created</th>
                  <th className="py-2.5 px-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {adminTeam.map(a => (
                  <tr key={a.id} className="hover:bg-surface-secondary/50 transition">
                    <td className="py-2.5 px-3 font-bold text-text">{a.email}</td>
                    <td className="py-2.5 px-3 text-muted">{a.full_name}</td>
                    <td className="py-2.5 px-3">
                      <span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${a.role === 'admin' ? 'bg-danger/20 text-danger border border-danger/30' : 'bg-primary/20 text-primary-light border border-primary/30'
                        }`}>
                        {a.role}
                      </span>
                    </td>
                    <td className="py-2.5 px-3 text-muted">{new Date(a.created_at).toLocaleDateString()}</td>
                    <td className="py-2.5 px-3 text-right space-x-3">
                      <button
                        type="button"
                        onClick={() => handleOpenEditAdminCreds(a)}
                        className="px-2.5 py-1 rounded-lg bg-surface-secondary hover:bg-surface-hover border border-border text-[11px] font-bold text-text inline-flex items-center gap-1"
                      >
                        <KeyRound className="h-3 w-3 text-accent" />
                        <span>Edit Credentials</span>
                      </button>
                      <button
                        onClick={() => handleUpdateAdminRole(a.id, a.role === 'admin' ? 'support_admin' : 'admin')}
                        className="text-[11px] font-bold text-primary-light hover:underline"
                      >
                        Set as {a.role === 'admin' ? 'Support Admin' : 'Full Admin'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Edit Admin Credentials Modal */}
          <AnimatePresence>
            {editingAdmin && (
              <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
                <div className="absolute inset-0 bg-black/75 backdrop-blur-sm" onClick={() => setEditingAdmin(null)} />
                <motion.div
                  initial={{ scale: 0.95, opacity: 0 }}
                  animate={{ scale: 1, opacity: 1 }}
                  exit={{ scale: 0.95, opacity: 0 }}
                  className="relative w-full max-w-md bg-surface border border-border rounded-3xl p-6 shadow-2xl space-y-4"
                >
                  <div className="flex items-center justify-between border-b border-border pb-3">
                    <div>
                      <h3 className="text-base font-black text-text flex items-center gap-2">
                        <KeyRound className="h-4 w-4 text-accent" />
                        <span>Update Admin Credentials</span>
                      </h3>
                      <p className="text-[11px] text-muted mt-0.5">Editing {editingAdmin.email}</p>
                    </div>
                    <button type="button" onClick={() => setEditingAdmin(null)} className="p-1.5 rounded-xl text-muted hover:text-text">
                      <X className="h-4 w-4" />
                    </button>
                  </div>

                  <form onSubmit={handleSaveAdminCredentials} autoComplete="off" className="space-y-3 text-xs">
                    <div>
                      <label className="font-bold text-muted block mb-1">Admin Login Email *</label>
                      <input
                        type="email"
                        required
                        autoComplete="off"
                        value={editAdminEmail}
                        onChange={e => setEditAdminEmail(e.target.value)}
                        className="w-full px-3.5 py-2 rounded-xl bg-surface-secondary border border-border text-text focus:outline-none focus:border-primary"
                      />
                    </div>
                    <div>
                      <label className="font-bold text-muted block mb-1">Full Name</label>
                      <input
                        type="text"
                        autoComplete="off"
                        value={editAdminName}
                        onChange={e => setEditAdminName(e.target.value)}
                        className="w-full px-3.5 py-2 rounded-xl bg-surface-secondary border border-border text-text focus:outline-none focus:border-primary"
                      />
                    </div>
                    <div>
                      <label className="font-bold text-muted block mb-1">Current Password (optional verification)</label>
                      <input
                        type="password"
                        autoComplete="new-password"
                        placeholder="Leave blank if unchanged"
                        value={editAdminCurrentPw}
                        onChange={e => setEditAdminCurrentPw(e.target.value)}
                        className="w-full px-3.5 py-2 rounded-xl bg-surface-secondary border border-border text-text focus:outline-none focus:border-primary"
                      />
                    </div>
                    <div>
                      <label className="font-bold text-muted block mb-1">New Password (min 6 chars, optional)</label>
                      <input
                        type="password"
                        autoComplete="new-password"
                        placeholder="Enter new password to change"
                        value={editAdminNewPw}
                        onChange={e => setEditAdminNewPw(e.target.value)}
                        className="w-full px-3.5 py-2 rounded-xl bg-surface-secondary border border-border text-text focus:outline-none focus:border-primary"
                      />
                    </div>

                    <div className="flex gap-2 pt-2 border-t border-border">
                      <button
                        type="button"
                        onClick={() => setEditingAdmin(null)}
                        className="flex-1 py-2 rounded-xl bg-surface-secondary border border-border text-muted hover:text-text font-bold"
                      >
                        Cancel
                      </button>
                      <button
                        type="submit"
                        disabled={savingAdminCreds}
                        className="flex-1 py-2 rounded-xl bg-accent hover:bg-accent-hover text-black font-extrabold disabled:opacity-50"
                      >
                        {savingAdminCreds ? 'Saving...' : 'Save Credentials'}
                      </button>
                    </div>
                  </form>
                </motion.div>
              </div>
            )}
          </AnimatePresence>
        </div>
      )}

      {/* ═════════════════════════════════════════════════════════════ */}
      {/* USER DETAIL MODAL                                              */}
      {/* ═════════════════════════════════════════════════════════════ */}
      <AnimatePresence>
        {selectedUserDetail && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
            <div className="absolute inset-0 bg-black/75 backdrop-blur-sm" onClick={() => setSelectedUserDetail(null)} />
            <motion.div
              initial={{ scale: 0.95, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              exit={{ scale: 0.95, opacity: 0 }}
              className="relative w-full max-w-3xl max-h-[85vh] bg-surface border border-border rounded-3xl p-6 sm:p-8 shadow-2xl overflow-y-auto space-y-6"
            >
              <div className="flex items-center justify-between border-b border-border pb-4">
                <div>
                  <div className="flex items-center gap-2">
                    <h3 className="text-lg font-black text-text">{selectedUserDetail.user.email}</h3>
                    {!selectedUserDetail.user.is_approved ? (
                      <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-amber-500/20 text-amber-300 border border-amber-500/30 flex items-center gap-1">
                        <Lock className="h-2.5 w-2.5" />
                        <span>Pending Approval</span>
                      </span>
                    ) : (
                      <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-500/20 text-emerald-400 border border-emerald-500/30 flex items-center gap-1">
                        <Check className="h-2.5 w-2.5" />
                        <span>Approved</span>
                      </span>
                    )}

                    {selectedUserDetail.user.is_non_payment && (
                      <span className="px-2 py-0.5 rounded text-[10px] font-extrabold bg-purple-500/20 text-purple-300 border border-purple-500/30 flex items-center gap-1">
                        <Sparkles className="h-2.5 w-2.5" />
                        <span>Enterprise (Complimentary)</span>
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-muted">User ID: {selectedUserDetail.user.id}</p>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => handleDownloadUserPdf(selectedUserDetail.user.id, selectedUserDetail.user.email)}
                    disabled={downloadingPdfUserId === selectedUserDetail.user.id}
                    className="px-3.5 py-1.5 rounded-xl bg-primary hover:bg-primary-hover text-xs font-extrabold text-white flex items-center gap-1.5 transition disabled:opacity-50"
                  >
                    {downloadingPdfUserId === selectedUserDetail.user.id ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Download className="h-3.5 w-3.5" />
                    )}
                    <span>Download PDF</span>
                  </button>
                  <button onClick={() => setSelectedUserDetail(null)} className="p-2 rounded-xl text-muted hover:text-text">
                    <X className="h-5 w-5" />
                  </button>
                </div>
              </div>

              {/* Quick Admin Actions Ribbon (Instruction 1 & 2) */}
              <div className="p-3.5 rounded-2xl bg-surface-secondary border border-border flex flex-wrap items-center justify-between gap-3 text-xs">
                <div className="flex items-center gap-2">
                  <span className="font-bold text-muted text-[11px] uppercase tracking-wider">Quick Actions:</span>
                  {!selectedUserDetail.user.is_approved && (
                    <button
                      onClick={() => handleQuickApprove(selectedUserDetail.user.id, selectedUserDetail.user.email)}
                      className="px-3 py-1.5 rounded-xl bg-emerald-500 hover:bg-emerald-400 text-black font-extrabold text-xs transition flex items-center gap-1.5 shadow-sm"
                    >
                      <Check className="h-3.5 w-3.5" />
                      <span>Approve User Sign-Up</span>
                    </button>
                  )}
                  <button
                    onClick={() => handleQuickToggleNonPayment(selectedUserDetail.user.id, selectedUserDetail.user.email, Boolean(selectedUserDetail.user.is_non_payment))}
                    className={`px-3 py-1.5 rounded-xl font-extrabold text-xs transition border flex items-center gap-1.5 ${selectedUserDetail.user.is_non_payment
                      ? 'bg-purple-500/20 text-purple-300 border-purple-500/40 hover:bg-purple-500/30'
                      : 'bg-accent/15 text-accent border-accent/30 hover:bg-accent/25'
                      }`}
                  >
                    <Sparkles className="h-3.5 w-3.5" />
                    <span>{selectedUserDetail.user.is_non_payment ? 'Switch to Standard Billing' : 'Set Complimentary Enterprise ($0)'}</span>
                  </button>
                </div>
                <div className="text-[11px] text-muted">
                  Plan: <strong className="text-text">{selectedUserDetail.user.is_non_payment ? 'Enterprise (Complimentary)' : selectedUserDetail.user.plan}</strong>
                </div>
              </div>

              {/* Connected Platforms (Status only, never tokens!) */}
              <div className="space-y-2">
                <h4 className="text-xs font-bold text-muted uppercase">Connected Social Platforms</h4>
                {selectedUserDetail.connected_platforms?.length === 0 ? (
                  <p className="text-xs text-muted">No external platforms connected.</p>
                ) : (
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                    {selectedUserDetail.connected_platforms?.map((cp: any) => (
                      <div key={cp.id} className="p-3 rounded-xl bg-surface-secondary border border-border text-xs space-y-1">
                        <div className="flex items-center gap-2">
                          <SocialIcon platform={cp.platform} className="h-4 w-4 shrink-0" />
                          <span className="font-bold text-text capitalize">
                            {cp.platform === 'twitter' ? 'X (Twitter)' : cp.platform}
                          </span>
                        </div>
                        <span className="text-[11px] text-muted block truncate">{cp.account_name || 'Active link'}</span>
                        <span className={`text-[10px] block font-bold ${cp.is_expired ? 'text-danger' : 'text-emerald-400'}`}>
                          {cp.is_expired ? 'Token Expired' : 'Active Connection'}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Associated Approver Accounts Under This User */}
              <div className="space-y-2">
                <h4 className="text-xs font-bold text-muted uppercase">Associated Approver Accounts</h4>
                {(!selectedUserDetail.approvers || selectedUserDetail.approvers.length === 0) ? (
                  <p className="text-xs text-muted">No Approver accounts assigned under this customer account.</p>
                ) : (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                    {selectedUserDetail.approvers.map((ap: any) => (
                      <div key={ap.member_id || ap.email} className="p-3 rounded-xl bg-surface-secondary border border-indigo-500/30 text-xs space-y-1">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-bold text-text truncate">{ap.full_name}</span>
                          <span className={`px-2 py-0.5 rounded-full text-[9px] font-extrabold uppercase ${ap.status === 'active' ? 'bg-emerald-500/15 text-emerald-400' : 'bg-amber-500/15 text-amber-300'
                            }`}>
                            {ap.status}
                          </span>
                        </div>
                        <div className="text-[11px] text-muted truncate">{ap.email}</div>
                        <div className="text-[10px] text-indigo-300">
                          Parent: {ap.parent_user_email} &bull; Brand: {ap.brand_name}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Brands */}
              <div className="space-y-2">
                <h4 className="text-xs font-bold text-muted uppercase">Registered Company / Brand</h4>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  {selectedUserDetail.brands?.map((b: any) => (
                    <div key={b.id} className="p-3 rounded-xl bg-surface-secondary border border-border text-xs space-y-1">
                      <div className="font-bold text-text">{b.name || b.business_name}</div>
                      <div className="text-muted text-[11px] truncate">{b.website_url || 'No URL'}</div>
                      <div className="flex items-center gap-1 mt-1">
                        {b.primary_color && <span className="h-3 w-3 rounded-full border" style={{ backgroundColor: b.primary_color }} />}
                        {b.secondary_color && <span className="h-3 w-3 rounded-full border" style={{ backgroundColor: b.secondary_color }} />}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>

      {/* ═════════════════════════════════════════════════════════════ */}
      {/* ACTION CONFIRMATION MODALS                                     */}
      {/* ═════════════════════════════════════════════════════════════ */}
      <AnimatePresence>
        {modalType && actionTargetUser && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
            <div className="absolute inset-0 bg-black/75 backdrop-blur-sm" onClick={() => setModalType(null)} />
            <motion.div
              initial={{ scale: 0.95, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              exit={{ scale: 0.95, opacity: 0 }}
              className="relative w-full max-w-md bg-surface border border-border rounded-3xl p-6 shadow-2xl space-y-4"
            >
              <h3 className="text-base font-black text-text capitalize">
                Confirm Action: {modalType.replace('_', ' ')}
              </h3>
              <p className="text-xs text-muted">
                Target User: <span className="font-bold text-text">{actionTargetUser.email}</span>
              </p>

              {modalType === 'change_plan' && (
                <div className="space-y-3 text-xs">
                  <div className="space-y-1">
                    <label className="font-bold text-muted">Select Target Plan</label>
                    <select
                      value={selectedNewPlan}
                      onChange={e => setSelectedNewPlan(e.target.value)}
                      className="w-full bg-surface-secondary border border-border rounded-xl px-3 py-2 text-xs font-bold text-text"
                    >
                      <option value="basic">Basic Plan ($20/mo • 300 credits)</option>
                      <option value="pro">Pro Plan ($40/mo • 700 credits)</option>
                      <option value="premium">Premium Plan ($90/mo • 1,500 credits)</option>
                      <option value="enterprise">Enterprise Plan (Negotiable / Custom)</option>
                      <option value="trial">14-Day Free Trial (15 credits)</option>
                    </select>
                  </div>

                  {selectedNewPlan === 'enterprise' && (
                    <div className="p-3.5 rounded-2xl bg-surface-secondary/80 border border-primary/30 space-y-3">
                      <p className="text-[11px] font-extrabold text-primary-light uppercase tracking-wider">
                        Enterprise Custom Agreement Limits
                      </p>
                      <div className="grid grid-cols-3 gap-2">
                        <div className="space-y-1">
                          <label className="text-[10px] font-bold text-muted">Price ($/mo)</label>
                          <input
                            type="number"
                            min={0}
                            value={entCustomPrice}
                            onChange={e => setEntCustomPrice(e.target.value)}
                            placeholder="e.g. 250"
                            className="w-full bg-surface border border-border rounded-lg px-2.5 py-1.5 text-xs font-bold text-text"
                          />
                        </div>
                        <div className="space-y-1">
                          <label className="text-[10px] font-bold text-muted">Credits / Mo</label>
                          <input
                            type="number"
                            min={1}
                            value={entCustomCredits}
                            onChange={e => setEntCustomCredits(e.target.value)}
                            placeholder="e.g. 3000"
                            className="w-full bg-surface border border-border rounded-lg px-2.5 py-1.5 text-xs font-bold text-text"
                          />
                        </div>
                        <div className="space-y-1">
                          <label className="text-[10px] font-bold text-muted">Max Companies</label>
                          <input
                            type="number"
                            min={1}
                            value={entCustomBrands}
                            onChange={e => setEntCustomBrands(e.target.value)}
                            placeholder="e.g. 5"
                            className="w-full bg-surface border border-border rounded-lg px-2.5 py-1.5 text-xs font-bold text-text"
                          />
                        </div>
                      </div>

                      <div className="space-y-1">
                        <label className="text-[10px] font-bold text-muted block">Allowed Social Platforms</label>
                        <div className="flex flex-wrap gap-1.5">
                          {[
                            { id: 'facebook', label: 'Facebook' },
                            { id: 'instagram', label: 'Instagram' },
                            { id: 'linkedin', label: 'LinkedIn' },
                            { id: 'twitter', label: 'X (Twitter)' },
                            { id: 'tiktok', label: 'TikTok' },
                          ].map(pl => {
                            const active = entCustomPlatforms.includes(pl.id)
                            return (
                              <button
                                key={pl.id}
                                type="button"
                                onClick={() => setEntCustomPlatforms(prev =>
                                  prev.includes(pl.id) ? prev.filter(x => x !== pl.id) : [...prev, pl.id]
                                )}
                                className={`px-2 py-1 rounded-lg text-[10px] font-bold border transition ${active
                                  ? 'bg-emerald-500/20 border-emerald-500/40 text-emerald-300'
                                  : 'bg-surface border-border text-muted opacity-60'
                                  }`}
                              >
                                {pl.label}
                              </button>
                            )
                          })}
                        </div>
                      </div>

                      <div className="space-y-1">
                        <label className="text-[10px] font-bold text-muted">Agreement Notes</label>
                        <input
                          type="text"
                          value={entNotes}
                          onChange={e => setEntNotes(e.target.value)}
                          placeholder="Custom SLA / Enterprise contract terms..."
                          className="w-full bg-surface border border-border rounded-lg px-2.5 py-1.5 text-xs text-text"
                        />
                      </div>
                    </div>
                  )}
                </div>
              )}

              {modalType === 'grant_credits' && (
                <div className="space-y-1 text-xs">
                  <label className="font-bold text-muted">Credits to Grant</label>
                  <input
                    type="number"
                    value={newPostsLimit}
                    onChange={e => setNewPostsLimit(parseInt(e.target.value) || 0)}
                    placeholder="e.g. 20"
                    className="w-full bg-surface-secondary border border-border rounded-xl px-3 py-2 text-xs font-bold text-text"
                  />
                </div>
              )}

              {modalType === 'extend_trial' && (
                <div className="space-y-1 text-xs">
                  <label className="font-bold text-muted">Days to Extend Trial</label>
                  <input
                    type="number"
                    value={newPostsLimit}
                    onChange={e => setNewPostsLimit(parseInt(e.target.value) || 0)}
                    placeholder="e.g. 14"
                    className="w-full bg-surface-secondary border border-border rounded-xl px-3 py-2 text-xs font-bold text-text"
                  />
                </div>
              )}

              {modalType === 'adjust_limits' && (
                <div className="space-y-1 text-xs">
                  <label className="font-bold text-muted">Override Monthly Posts Used</label>
                  <input
                    type="number"
                    value={newPostsLimit}
                    onChange={e => setNewPostsLimit(parseInt(e.target.value) || 0)}
                    className="w-full bg-surface-secondary border border-border rounded-xl px-3 py-2 text-xs font-bold text-text"
                  />
                </div>
              )}

              {modalType === 'delete' && (
                <div className="space-y-3 text-xs bg-danger/10 border border-danger/30 rounded-2xl p-4">
                  <div className="flex items-start gap-2.5 text-danger">
                    <AlertTriangle className="h-5 w-5 shrink-0 mt-0.5" />
                    <div>
                      <p className="font-extrabold text-xs">Two-Step Deletion: Step 1 (Soft Delete)</p>
                      <p className="text-[11px] text-muted mt-1 leading-relaxed">
                        The account is immediately blocked, active sessions revoked, and all data hidden.
                        The account can be <strong>restored within 30 days</strong>.
                        After 30 days, the scheduled cleanup job permanently purges all assets.
                      </p>
                    </div>
                  </div>

                  <div className="pt-1">
                    <button
                      type="button"
                      onClick={() => handleDownloadUserPdf(actionTargetUser.id, actionTargetUser.email)}
                      className="w-full py-2 px-3 rounded-xl bg-surface-secondary border border-border hover:bg-surface-hover text-text font-bold text-xs flex items-center justify-center gap-2 transition"
                    >
                      <Download className="h-3.5 w-3.5 text-accent" />
                      <span>Download Account PDF Backup</span>
                    </button>
                  </div>

                  <div className="space-y-1.5 pt-1">
                    <label className="font-bold text-text text-[11px] block">
                      Type exact email <span className="font-mono text-danger font-black">{actionTargetUser.email}</span> to confirm:
                    </label>
                    <input
                      type="text"
                      placeholder={actionTargetUser.email}
                      value={confirmEmailInput}
                      onChange={e => setConfirmEmailInput(e.target.value)}
                      className="w-full bg-surface-secondary border border-border focus:border-danger rounded-xl px-3 py-2 text-xs text-text font-mono"
                    />
                  </div>

                  <div className="pt-2">
                    <label className="flex items-start gap-2.5 p-2.5 rounded-xl bg-danger/15 border border-danger/30 text-xs text-text cursor-pointer hover:bg-danger/20 transition">
                      <input
                        type="checkbox"
                        checked={isPermanentDelete}
                        onChange={e => setIsPermanentDelete(e.target.checked)}
                        className="h-4 w-4 rounded accent-rose-500 mt-0.5 shrink-0"
                      />
                      <div>
                        <span className="font-extrabold text-danger block">Permanently Purge Immediately</span>
                        <span className="text-[11px] text-muted block leading-tight mt-0.5">
                          Skip the 30-day soft-delete grace period and permanently delete this user and all data immediately.
                        </span>
                      </div>
                    </label>
                  </div>
                </div>
              )}

              {modalType === 'purge' && (
                <div className="space-y-2 text-xs bg-danger/15 border border-danger/40 rounded-2xl p-4 text-danger">
                  <div className="flex items-start gap-2.5">
                    <AlertTriangle className="h-5 w-5 shrink-0 mt-0.5" />
                    <div>
                      <p className="font-extrabold text-sm">Step 2: Permanent Purge</p>
                      <p className="text-xs text-text/80 mt-1 leading-relaxed">
                        This permanently deletes all brands, posts, images in storage, and revokes OAuth tokens. Billing records are kept anonymized for financial compliance.
                      </p>
                    </div>
                  </div>
                </div>
              )}

              <div className="space-y-1 text-xs">
                <label className="font-bold text-muted">Audit Log Reason</label>
                <input
                  type="text"
                  placeholder="Reason for audit log..."
                  value={actionReason}
                  onChange={e => setActionReason(e.target.value)}
                  className="w-full bg-surface-secondary border border-border rounded-xl px-3 py-2 text-xs text-text"
                />
              </div>

              <div className="flex gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setModalType(null)}
                  className="flex-1 py-2 rounded-xl bg-surface-secondary border border-border text-xs font-bold text-muted hover:text-text"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={executeUserAction}
                  disabled={
                    actionSubmitting ||
                    (modalType === 'delete' && confirmEmailInput.trim().toLowerCase() !== actionTargetUser.email.toLowerCase())
                  }
                  className={`flex-1 py-2 rounded-xl font-extrabold text-xs transition disabled:opacity-50 ${modalType === 'delete' || modalType === 'purge'
                    ? 'bg-danger hover:bg-danger-hover text-white'
                    : 'bg-accent hover:bg-accent-hover text-black'
                    }`}
                >
                  {actionSubmitting
                    ? 'Processing...'
                    : modalType === 'delete'
                      ? (isPermanentDelete ? 'Permanently Purge Now' : 'Soft Delete User')
                      : modalType === 'purge'
                        ? 'Permanently Purge'
                        : 'Confirm Action'}
                </button>
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>

      {/* Admin Create Free Account Modal */}
      <AdminCreateUserModal
        isOpen={isCreateUserModalOpen}
        onClose={() => setIsCreateUserModalOpen(false)}
        onSuccess={fetchUsers}
      />
    </div>
  )
}

export default function AdminPortalPage() {
  return (
    <Suspense fallback={<div className="p-8 text-center text-muted">Loading Admin Portal...</div>}>
      <AdminPortalContent />
    </Suspense>
  )
}
