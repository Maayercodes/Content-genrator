'use client'

import { useState, useEffect, useRef } from 'react'
import { useRouter } from 'next/navigation'
import { motion, AnimatePresence } from 'framer-motion'
import {
  Loader2,
  Download,
  Globe,
  Share2,
  Users,
  Layout,
  ArrowRight,
  RefreshCw,
  Zap,
  CheckCircle,
  Megaphone,
  ExternalLink,
  Image as ImageIcon,
  Upload,
  X,
  Sparkles,
  Sliders,
  Check,
  RotateCcw,
  Eye,
  Layers,
  Copy,
  Calendar,
  ShieldCheck,
  AlertTriangle,
  ChevronLeft,
  ChevronRight,
  UserPlus,
  Edit3
} from 'lucide-react'
import api, {
  uploadReferenceImage,
  generateSessionVariants,
  selectSessionVariant,
  regenerateSingleVariant,
  editGeneratedImage,
  getUserCredits,
  getBillingStatus,
  submitPostForApproval,
  getApprovalsTeam
} from '@/lib/api'
import { resolveMediaUrl } from '@/lib/media'
import {
  SessionResult,
  ReferenceImageItem,
  SessionVariantItem,
  MultiVariantSessionResult
} from '@/lib/types'
import { toast } from 'react-hot-toast'
import CopyButton from '@/components/ui/CopyButton'
import Skeleton from '@/components/ui/Skeleton'

// Progress stages for generating variants
const PROGRESS_STAGES = [
  { pct: 0, label: 'Initializing session...' },
  { pct: 15, label: 'Analyzing brand tone & references...' },
  { pct: 30, label: 'Drafting multi-channel copy...' },
  { pct: 50, label: 'Designing brand visual layouts...' },
  { pct: 75, label: 'Rendering crisp HTML/CSS typography variants...' },
  { pct: 90, label: 'Harmonizing brand logos and CTA overlays...' },
  { pct: 100, label: 'Your variants are ready! 🎉' },
]

export default function SessionPage() {
  const router = useRouter()
  const [phase, setPhase] = useState<1 | 2 | 3>(1) // 1: Form & Reference, 2: Generating, 3: Results
  const [businessName, setBusinessName] = useState('your business')
  const [sessionId, setSessionId] = useState<string>('')

  // Selection states
  const [specialMode, setSpecialMode] = useState<'normal' | 'special'>('normal')
  const [specialDetails, setSpecialDetails] = useState('')

  // ─── Generation Mode (Mode 1: Single Image Default vs Mode 2: Multi-Slide Carousel) ───
  const [generationMode, setGenerationMode] = useState<'single' | 'carousel'>('single')
  const [slideCount, setSlideCount] = useState<number>(5)
  const [slidePrompts, setSlidePrompts] = useState<string[]>(['', '', '', '', ''])
  const [activeCarouselIndex, setActiveCarouselIndex] = useState<number>(0)

  const handleSlideCountChange = (newCount: number) => {
    const clamped = Math.max(2, Math.min(15, Number.isNaN(newCount) ? 5 : newCount))
    setSlideCount(clamped)
    setSlidePrompts(prev => {
      if (prev.length === clamped) return prev
      if (prev.length > clamped) return prev.slice(0, clamped)
      return [...prev, ...Array(clamped - prev.length).fill('')]
    })
  }

  const handleSlidePromptChange = (idx: number, val: string) => {
    setSlidePrompts(prev => {
      const next = [...prev]
      next[idx] = val
      return next
    })
  }

  const getSlidePlaceholder = (idx: number, total: number) => {
    if (idx === 0) return 'Introduce the main topic with an attractive headline.'
    if (idx === 1) return 'Explain the first key point.'
    if (idx === 2 && total > 3) return 'Highlight the second key point.'
    if (idx === total - 1) return 'Include a conclusion and call to action.'
    return `Present additional information, insight, or benefit for Slide ${idx + 1}.`
  }

  // ─── Approval Account Validation State ────────────────────────────────────
  const [hasApproverAccount, setHasApproverAccount] = useState<boolean | null>(null)
  const [noApproverWarning, setNoApproverWarning] = useState<boolean>(false)

  // ─── Reference Area States ────────────────────────────────────────────────
  const [referenceContext, setReferenceContext] = useState('')
  const [referenceImages, setReferenceImages] = useState<ReferenceImageItem[]>([])
  const [isDragging, setIsDragging] = useState(false)
  const fileInputRef = useRef<HTMLInputElement>(null)

  // ─── Image Resolution & Platform Plan Entitlements ────────────────────────
  const [selectedResolution, setSelectedResolution] = useState<'1K' | '2K' | '4K'>('1K')
  const [supportedResolutions, setSupportedResolutions] = useState<string[]>(['1K', '2K', '4K'])
  const [allowedPlatforms, setAllowedPlatforms] = useState<string[]>([
    'linkedin',
    'facebook',
    'instagram',
    'twitter',
    'tiktok'
  ])
  const generationIdempotencyRef = useRef<string | null>(null)

  const resolutionCreditCost = selectedResolution === '4K' ? 4 : selectedResolution === '2K' ? 2 : 1

  // ─── Target Social Platforms Selection ────────────────────────────────────
  const [selectedPlatforms, setSelectedPlatforms] = useState<string[]>([
    'linkedin',
    'facebook',
    'instagram',
    'twitter',
    'tiktok'
  ])

  const togglePlatform = (p: string) => {
    if (!isUnlimitedAccount && !allowedPlatforms.includes(p)) {
      const label = p === 'twitter' ? 'X (Twitter)' : p === 'tiktok' ? 'TikTok' : p
      toast.error(`${label} is not available on your ${planName} plan. Upgrade to Pro or Premium to unlock all social platforms.`)
      return
    }
    setSelectedPlatforms(prev =>
      prev.includes(p)
        ? prev.filter(x => x !== p)
        : [...prev, p]
    )
  }

  const toggleAllPlatforms = () => {
    if (selectedPlatforms.length > 0) {
      setSelectedPlatforms([])
    } else {
      const targetList = isUnlimitedAccount
        ? ['linkedin', 'facebook', 'instagram', 'twitter', 'tiktok']
        : allowedPlatforms
      setSelectedPlatforms(targetList)
    }
  }

  // ─── Generation & Variant Results States ──────────────────────────────────
  const [isGenerating, setIsGenerating] = useState(false)
  const [variantSessionData, setVariantSessionData] = useState<MultiVariantSessionResult | null>(null)
  const [selectedVariantId, setSelectedVariantId] = useState<string>('')
  const [selectedVariantIds, setSelectedVariantIds] = useState<string[]>([])
  const [selectedVariantImage, setSelectedVariantImage] = useState<string>('')
  const [imageLoadError, setImageLoadError] = useState(false)
  const [cardImageErrors, setCardImageErrors] = useState<Record<string, boolean>>({})
  const [activePlatformTab, setActivePlatformTab] = useState('instagram_post')
  const [platformCopies, setPlatformCopies] = useState<Record<string, {
    caption: string
    hashtags: string[]
    best_time?: string
    call_to_action?: string
  }>>({})


  // Editable Copy for Selected Variant
  const [captionText, setCaptionText] = useState('')
  const [hashtagsList, setHashtagsList] = useState<string[]>([])

  // Modal Full-Size Preview
  const [previewImageUrl, setPreviewImageUrl] = useState<string | null>(null)

  // Editable Image Modal State
  const [editingVariant, setEditingVariant] = useState<SessionVariantItem | null>(null)
  const [editImgMode, setEditImgMode] = useState<'ai_edit' | 'template_overlay'>('ai_edit')
  const [editImgInstruction, setEditImgInstruction] = useState('')
  const [editImgHeadline, setEditImgHeadline] = useState('')
  const [editImgSubtext, setEditImgSubtext] = useState('')
  const [editImgCta, setEditImgCta] = useState('')
  const [editImgWebsite, setEditImgWebsite] = useState('')
  const [editImgEmail, setEditImgEmail] = useState('')
  const [editImgPhone, setEditImgPhone] = useState('')
  const [brandWebsiteDefault, setBrandWebsiteDefault] = useState('')
  const [brandEmailDefault, setBrandEmailDefault] = useState('')
  const [isApplyingImageEdit, setIsApplyingImageEdit] = useState(false)

  // Regenerating state per variant
  const [regeneratingId, setRegeneratingId] = useState<string | null>(null)
  const [savingSelection, setSavingSelection] = useState(false)
  const [requireApproval, setRequireApproval] = useState(false)
  const [submittingApproval, setSubmittingApproval] = useState(false)
  const [savedPostId, setSavedPostId] = useState<string | null>(null)

  // Credits & Limits
  const [creditsRemaining, setCreditsRemaining] = useState<number>(300)
  const [planName, setPlanName] = useState<string>('Basic')
  const [maxVariantsAllowed, setMaxVariantsAllowed] = useState<number>(2)
  const [isUnlimitedAccount, setIsUnlimitedAccount] = useState<boolean>(false)

  // Reset idempotency key whenever core generation inputs change
  useEffect(() => {
    generationIdempotencyRef.current = null
  }, [selectedResolution, generationMode, slideCount, referenceContext, specialMode, specialDetails, selectedPlatforms])

  // Progress Bar State
  const [progress, setProgress] = useState(0)
  const [progressLabel, setProgressLabel] = useState('Starting...')
  const progressTimersRef = useRef<ReturnType<typeof setTimeout>[]>([])

  // Load Session and Brand on Mount
  useEffect(() => {
    const initSession = async () => {
      try {
        const brandRes = await api.get('/brand/profile').catch(() => null)
        if (brandRes?.data?.business_name) {
          setBusinessName(brandRes.data.business_name)
        }
        if (brandRes?.data?.website_url) {
          setBrandWebsiteDefault(brandRes.data.website_url.replace(/^https?:\/\//i, '').replace(/\/$/, ''))
        }
        const profRes = await api.get('/auth/me').catch(() => null)
        if (profRes?.data?.user?.email || profRes?.data?.email) {
          setBrandEmailDefault(profRes.data.user?.email || profRes.data.email)
        }
        if (brandRes?.data?.require_approval) {
          setRequireApproval(Boolean(brandRes.data.require_approval))
        }

        const sessionRes = await api.post('/sessions/questions').catch(() => null)
        if (sessionRes?.data?.session_id) {
          setSessionId(sessionRes.data.session_id)
        }

        const [credData, billStatus] = await Promise.all([
          getUserCredits().catch(() => null),
          getBillingStatus().catch(() => null)
        ])
        if (credData?.is_non_payment || credData?.is_unlimited || billStatus?.plan_id === 'non_payment') {
          setIsUnlimitedAccount(true)
          setCreditsRemaining(999999)
          setPlanName('Unlimited Free')
        } else if (credData && typeof credData.balance === 'number') {
          setIsUnlimitedAccount(false)
          setCreditsRemaining(credData.balance)
          if (billStatus?.plan_name) setPlanName(billStatus.plan_name)
          else if (credData.plan) setPlanName(credData.plan)
        }
        if (billStatus) {
          if (Array.isArray(billStatus.allowed_platforms) && billStatus.allowed_platforms.length > 0) {
            setAllowedPlatforms(billStatus.allowed_platforms)
            if (!credData?.is_non_payment && !credData?.is_unlimited && billStatus.plan_id !== 'non_payment') {
              setSelectedPlatforms(prev => prev.filter(p => billStatus.allowed_platforms.includes(p)))
            }
          }
          if (Array.isArray(billStatus.supported_resolutions) && billStatus.supported_resolutions.length > 0) {
            setSupportedResolutions(billStatus.supported_resolutions)
            if (!billStatus.supported_resolutions.includes('1K')) {
              setSelectedResolution(billStatus.supported_resolutions[0] as '1K' | '2K' | '4K')
            }
          }
        }

        const teamRes = await getApprovalsTeam().catch(() => null)
        if (teamRes) {
          const approverCount = typeof teamRes.active_approvers_count === 'number'
            ? teamRes.active_approvers_count
            : (teamRes.members || []).filter((m: any) => m.role === 'approver').length
          setHasApproverAccount(approverCount > 0)
        }
      } catch (err) {
        console.error('Failed to initialize session:', err)
      }
    }
    initSession()
  }, [])

  // Clear timers on unmount
  useEffect(() => {
    return () => {
      progressTimersRef.current.forEach(clearTimeout)
    }
  }, [])

  const startProgressBar = () => {
    setProgress(0)
    setProgressLabel('Analyzing brand tone & strategic focus...')
    progressTimersRef.current.forEach(clearTimeout)
    progressTimersRef.current = []

    const schedule = [
      { delay: 400, pct: 12, label: 'Analyzing brand tone & references...' },
      { delay: 2500, pct: 28, label: 'Drafting multi-channel copy & hashtags...' },
      { delay: 6000, pct: 46, label: 'Formulating hero visual concepts...' },
      { delay: 11000, pct: 68, label: 'Rendering crisp HTML/CSS typography layouts...' },
      { delay: 18000, pct: 84, label: 'Harmonizing brand logos and CTA overlays...' },
      { delay: 25000, pct: 92, label: 'Polishing high-retina visual variants...' },
      { delay: 35000, pct: 96, label: 'Finalizing design files...' },
    ]

    schedule.forEach(({ delay, pct, label }) => {
      const timer = setTimeout(() => {
        setProgress(pct)
        setProgressLabel(label)
      }, delay)
      progressTimersRef.current.push(timer)
    })

    // Fail-safe timeout: after 110 seconds, alert the user rather than leaving them hanging indefinitely
    const timeoutTimer = setTimeout(() => {
      if (phase === 2) {
        toast.error('Generation took longer than expected. Please try again or simplify inputs.')
        setPhase(1)
        setIsGenerating(false)
      }
    }, 110000)
    progressTimersRef.current.push(timeoutTimer)
  }

  const completeProgressBar = () => {
    progressTimersRef.current.forEach(clearTimeout)
    setProgress(100)
    setProgressLabel('Your variants are ready! 🎉')
  }

  // ─── Reference Image File Upload Handlers ─────────────────────────────────
  const handleFilesAdded = async (files: FileList | File[]) => {
    const fileArray = Array.from(files)
    if (referenceImages.length + fileArray.length > 3) {
      toast.error('You can upload up to 3 reference images maximum.')
      return
    }

    for (const file of fileArray) {
      if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
        toast.error(`${file.name}: Only JPG, PNG, and WebP images are allowed.`)
        continue
      }
      if (file.size > 8 * 1024 * 1024) {
        toast.error(`${file.name} exceeds 8MB maximum size limit.`)
        continue
      }

      const tempId = Math.random().toString(36).substring(7)
      const previewUrl = URL.createObjectURL(file)

      const newItem: ReferenceImageItem = {
        id: tempId,
        file,
        preview: previewUrl,
        mode: 'use_photo',
        filename: file.name,
        uploading: true
      }

      setReferenceImages(prev => [...prev, newItem])

      // Upload in background to validate, strip EXIF, and store in private R2
      try {
        const uploadRes = await uploadReferenceImage(file, 'use_photo')
        setReferenceImages(prev =>
          prev.map(item => item.id === tempId ? {
            ...item,
            url: uploadRes.url,
            filename: uploadRes.filename,
            uploading: false
          } : item)
        )
      } catch (err: any) {
        const errMsg = err.response?.data?.detail || 'Upload failed'
        toast.error(`Error uploading ${file.name}: ${errMsg}`)
        setReferenceImages(prev => prev.filter(item => item.id !== tempId))
      }
    }
  }

  const handleModeChange = (id: string, mode: 'use_photo' | 'style_inspiration') => {
    setReferenceImages(prev =>
      prev.map(item => item.id === id ? { ...item, mode } : item)
    )
  }

  const handleRemoveImage = (id: string) => {
    setReferenceImages(prev => prev.filter(item => item.id !== id))
  }

  // ─── Generate Variants Action ─────────────────────────────────────────────
  const executeVariantGeneration = async () => {
    if (selectedPlatforms.length === 0) {
      toast.error('Please select at least one allowed social platform.')
      return
    }
    if (!isUnlimitedAccount && creditsRemaining < resolutionCreditCost) {
      toast.error(`Generating in ${selectedResolution} requires ${resolutionCreditCost} credit(s), while you have ${creditsRemaining} remaining.`)
      return
    }

    if (!generationIdempotencyRef.current) {
      generationIdempotencyRef.current = `gen_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`
    }

    setIsGenerating(true)
    setPhase(2)
    startProgressBar()

    try {
      const activeSessionId = sessionId || 'session_default'
      const normalizedSlidePrompts = generationMode === 'carousel'
        ? Array.from({ length: slideCount }, (_, i) => (slidePrompts[i] || '').trim() || getSlidePlaceholder(i, slideCount))
        : undefined

      const payload = {
        session_id: activeSessionId,
        answer_1: specialMode === 'special' ? `Special highlight: ${specialDetails}` : 'Normal day brand strategy focus',
        answer_2: 'All primary channels (Instagram, LinkedIn, Facebook)',
        answer_3: specialDetails || 'Standard high-value engaging branded update',
        context_text: referenceContext.trim() || undefined,
        reference_images: referenceImages.map(img => ({
          url: img.url || img.preview,
          mode: img.mode,
          filename: img.filename
        })),
        target_platform: activePlatformTab,
        selected_platforms: selectedPlatforms,
        variant_count: generationMode === 'carousel' ? slideCount : 2,
        generation_mode: generationMode,
        slide_count: generationMode === 'carousel' ? slideCount : undefined,
        slide_prompts: normalizedSlidePrompts,
        resolution: selectedResolution,
        idempotency_key: generationIdempotencyRef.current
      }

      const res: MultiVariantSessionResult = await generateSessionVariants(payload)
      if (res) {
        generationIdempotencyRef.current = null
        if (res.is_non_payment || res.is_unlimited) {
          setIsUnlimitedAccount(true)
          setCreditsRemaining(999999)
        } else if (typeof res.credits_remaining === 'number') {
          setCreditsRemaining(res.credits_remaining)
        }
        if (typeof window !== 'undefined') {
          window.dispatchEvent(new CustomEvent('brandflux:credits_updated'))
        }
        completeProgressBar()
        setTimeout(() => {
          setVariantSessionData(res)
          if (res.is_non_payment || res.is_unlimited) {
            setIsUnlimitedAccount(true)
            setCreditsRemaining(999999)
          } else {
            setCreditsRemaining(res.credits_remaining)
          }
          setPlanName(res.plan)
          setMaxVariantsAllowed(res.max_variants_allowed)
          setActiveCarouselIndex(0)
          setNoApproverWarning(false)

          // Multi-channel copy state initialization
          const rawPosts = res.platform_posts || {}

          const formatWithTags = (caption?: string, tags?: string[]) => {
            const cap = (caption || '').trim()
            if (!tags || tags.length === 0) return cap
            if (cap.includes('#')) return cap
            const tagStr = tags.map(t => t.startsWith('#') ? t : `#${t}`).join(' ')
            return cap ? `${cap}\n\n${tagStr}` : tagStr
          }

          const rawIgTags = rawPosts.instagram_post?.hashtags || res.hashtags || []
          const rawLiTags = rawPosts.linkedin_post?.hashtags || (res.hashtags || []).slice(0, 5)
          const rawFbTags = rawPosts.facebook_post?.hashtags || (res.hashtags || []).slice(0, 3)
          const rawTwTags = rawPosts.twitter_post?.hashtags || (res.hashtags || []).slice(0, 2)
          const rawTtTags = rawPosts.tiktok?.hashtags || ['#fyp', '#trending', '#viral', ...(res.hashtags || []).slice(0, 2)]

          const initialCopies: Record<string, any> = {
            instagram_post: {
              caption: formatWithTags(rawPosts.instagram_post?.caption || res.caption || '', rawIgTags),
              hashtags: rawIgTags,
              best_time: rawPosts.instagram_post?.best_time || res.posting_time_suggestion || 'Today 7:00 PM',
              call_to_action: rawPosts.instagram_post?.call_to_action || res.call_to_action
            },
            linkedin_post: {
              caption: formatWithTags(rawPosts.linkedin_post?.caption || res.caption || '', rawLiTags),
              hashtags: rawLiTags,
              best_time: rawPosts.linkedin_post?.best_time || 'Tuesday 9:00 AM',
              call_to_action: rawPosts.linkedin_post?.call_to_action || 'Share your thoughts below'
            },
            facebook_post: {
              caption: formatWithTags(rawPosts.facebook_post?.caption || res.caption || '', rawFbTags),
              hashtags: rawFbTags,
              best_time: rawPosts.facebook_post?.best_time || 'Today 1:00 PM',
              call_to_action: rawPosts.facebook_post?.call_to_action || 'Comment below!'
            },
            twitter_post: {
              caption: formatWithTags(rawPosts.twitter_post?.caption || (res.caption ? res.caption.slice(0, 220) : ''), rawTwTags),
              hashtags: rawTwTags,
              best_time: rawPosts.twitter_post?.best_time || 'Today 12:00 PM',
              call_to_action: rawPosts.twitter_post?.call_to_action || 'RT if you agree'
            },
            tiktok: {
              caption: formatWithTags(rawPosts.tiktok?.caption || (res.caption ? `${res.caption.split('\n')[0]} 👀 Drop your thoughts below! 👇` : ''), rawTtTags),
              hashtags: rawTtTags,
              best_time: rawPosts.tiktok?.best_time || 'Today 8:00 PM',
              call_to_action: rawPosts.tiktok?.call_to_action || 'Follow for daily tips'
            }
          }

          setPlatformCopies(initialCopies)
          setActivePlatformTab('instagram_post')
          setCaptionText(initialCopies.instagram_post.caption)
          setHashtagsList(initialCopies.instagram_post.hashtags)

          // Set default selected variant(s)
          if (res.generation_mode === 'carousel' && res.variants?.length > 0) {
            const allSlideIds = res.variants.map(v => v.id)
            setSelectedVariantId(res.variants[0].id)
            setSelectedVariantIds(allSlideIds)
            setSelectedVariantImage(res.variants[0].image_url)
          } else {
            const initialSelected = res.variants?.find(v => v.is_selected) || res.variants?.[0]
            if (initialSelected) {
              setSelectedVariantId(initialSelected.id)
              setSelectedVariantIds([initialSelected.id])
              setSelectedVariantImage(initialSelected.image_url)
            }
          }

          setPhase(3)
          if (res.generation_status === 'failed' || res.variants?.every(v => v.source === 'fallback')) {
            toast.error(res.generation_error || 'AI generation failed - showing local emergency templates', { duration: 6000 })
          } else if (res.generation_status === 'partial') {
            toast('Some variants used emergency fallback templates', { icon: '⚠️', duration: 4000 })
          } else if (res.generation_mode === 'carousel') {
            toast.success(`Generated ${res.variants?.length || slideCount}-slide carousel post!`)
          } else {
            toast.success('Generated tailored image variants!')
          }
        }, 600)
      }
    } catch (err: any) {
      console.error('Variant generation failed:', err)
      progressTimersRef.current.forEach(clearTimeout)
      const detail = err.response?.data?.detail
      const msg = typeof detail === 'object' ? (detail?.message || JSON.stringify(detail)) : (detail || 'Failed to generate variants. Please try again.')
      toast.error(msg)
      setPhase(1)
    } finally {
      setIsGenerating(false)
    }
  }

  // ─── Select One or Both Variants ──────────────────────────────────────────
  const commitVariantSelection = async (ids: string[]) => {
    if (!variantSessionData || ids.length === 0) return
    const primaryVar = variantSessionData.variants.find(v => v.id === ids[0]) || variantSessionData.variants[0]
    if (!primaryVar) return

    setSelectedVariantId(primaryVar.id)
    setSelectedVariantIds(ids)
    setSelectedVariantImage(primaryVar.image_url)

    setVariantSessionData(prev => prev ? ({
      ...prev,
      variants: prev.variants.map(v => ({
        ...v,
        is_selected: ids.includes(v.id)
      }))
    }) : null)

    try {
      setSavingSelection(true)
      const res = await selectSessionVariant({
        variant_id: primaryVar.id,
        variant_ids: ids,
        session_id: variantSessionData.session_id,
        adjusted_caption: captionText,
        adjusted_hashtags: hashtagsList,
        target_platform: activePlatformTab,
        platform_copies: platformCopies,
        selected_platforms: selectedPlatforms,
        generation_mode: variantSessionData.generation_mode
      })
      if (res?.image_url) {
        setSelectedVariantImage(res.image_url)
      }
      if (res?.post_id) {
        setSavedPostId(res.post_id)
      }
      toast.success(ids.length > 1 ? 'Both variants selected side-by-side for single post!' : 'Saved as active selected post!')
      if (typeof window !== 'undefined') {
        window.dispatchEvent(new CustomEvent('brandflux:credits_updated'))
      }
    } catch (err: any) {
      console.error('Failed to commit variant selection:', err)
    } finally {
      setSavingSelection(false)
    }
  }

  const handleSelectVariant = async (variant: SessionVariantItem, toggleMulti: boolean = false) => {
    if (!variantSessionData) return
    let nextIds: string[] = [variant.id]
    if (toggleMulti) {
      if (selectedVariantIds.includes(variant.id)) {
        const remaining = selectedVariantIds.filter(id => id !== variant.id)
        nextIds = remaining.length > 0 ? remaining : [variant.id]
      } else {
        nextIds = variantSessionData.variants
          .filter(v => selectedVariantIds.includes(v.id) || v.id === variant.id)
          .map(v => v.id)
      }
    }
    await commitVariantSelection(nextIds)
  }

  const handleSelectBothVariants = async () => {
    if (!variantSessionData) return
    const allIds = variantSessionData.variants.map(v => v.id)
    if (selectedVariantIds.length === allIds.length && allIds.length > 1) {
      await commitVariantSelection([allIds[0]])
    } else {
      await commitVariantSelection(allIds)
    }
  }

  // ─── Multi-Platform Tabs Switching ──────────────────────────────────────────
  const switchPlatformTab = (platformKey: string) => {
    // Save current active copy into state before switching
    setPlatformCopies(prev => ({
      ...prev,
      [activePlatformTab]: {
        ...(prev[activePlatformTab] || {}),
        caption: captionText,
        hashtags: hashtagsList
      }
    }))

    setActivePlatformTab(platformKey)

    const target = platformCopies[platformKey]
    if (target) {
      const cap = target.caption || ''
      const tags = target.hashtags || []
      const finalCap = (!cap.includes('#') && tags.length > 0)
        ? `${cap}\n\n${tags.map((t: string) => t.startsWith('#') ? t : `#${t}`).join(' ')}`.trim()
        : cap
      setCaptionText(finalCap)
      setHashtagsList(tags)
    }
  }

  const handleCaptionChange = (val: string) => {
    setCaptionText(val)
    setPlatformCopies(prev => ({
      ...prev,
      [activePlatformTab]: {
        ...(prev[activePlatformTab] || {}),
        caption: val
      }
    }))
  }

  const handleProceedToCalendar = async () => {
    if (variantSessionData && selectedVariantId) {
      try {
        const res = await selectSessionVariant({
          variant_id: selectedVariantId,
          variant_ids: selectedVariantIds.length > 0 ? selectedVariantIds : [selectedVariantId],
          session_id: variantSessionData.session_id,
          adjusted_caption: captionText,
          adjusted_hashtags: hashtagsList,
          target_platform: activePlatformTab,
          platform_copies: platformCopies,
          selected_platforms: selectedPlatforms
        })
        if (res?.post_id) {
          setSavedPostId(res.post_id)
        }
      } catch (e) {
        console.error('Error committing selection before calendar:', e)
      }
    }
    router.push('/calendar')
  }

  const handleSubmitForApproval = async () => {
    if (!variantSessionData || !selectedVariantId) return

    // Pre-check if brand has an Approval Account created
    try {
      const teamCheck = await getApprovalsTeam().catch(() => null)
      if (teamCheck) {
        const approverCount = typeof teamCheck.active_approvers_count === 'number'
          ? teamCheck.active_approvers_count
          : (teamCheck.members || []).filter((m: any) => m.role === 'approver').length
        setHasApproverAccount(approverCount > 0)
        if (approverCount === 0) {
          setNoApproverWarning(true)
          return
        }
      } else if (hasApproverAccount === false) {
        setNoApproverWarning(true)
        return
      }
    } catch {
      // Fall through to backend validation
    }

    setSubmittingApproval(true)
    setNoApproverWarning(false)
    try {
      const isCarousel = variantSessionData.generation_mode === 'carousel'
      const effectiveIds = isCarousel
        ? variantSessionData.variants.map(v => v.id)
        : (selectedVariantIds.length > 0 ? selectedVariantIds : [selectedVariantId])

      const res = await selectSessionVariant({
        variant_id: selectedVariantId,
        variant_ids: effectiveIds,
        session_id: variantSessionData.session_id,
        adjusted_caption: captionText,
        adjusted_hashtags: hashtagsList,
        target_platform: activePlatformTab,
        platform_copies: platformCopies,
        selected_platforms: selectedPlatforms,
        generation_mode: variantSessionData.generation_mode
      })
      const postId = res?.post_id || res?.parent_post_id || savedPostId
      if (postId) {
        setSavedPostId(postId)
        await submitPostForApproval(postId)
        toast.success('Post submitted for approver review!')
        router.push('/approvals')
      } else {
        toast.error('Could not resolve post ID for approval.')
      }
    } catch (err: any) {
      console.error('Failed to submit post for approval:', err)
      const detail = err.response?.data?.detail
      const code = typeof detail === 'object' ? detail?.code : undefined
      const msg = typeof detail === 'object' ? detail?.message : detail
      if (code === 'NO_APPROVER_ACCOUNT' || (typeof msg === 'string' && msg.includes("haven't created an Approval Account yet"))) {
        setHasApproverAccount(false)
        setNoApproverWarning(true)
        return
      }
      toast.error(typeof msg === 'string' ? msg : 'Failed to submit post for approval.')
    } finally {
      setSubmittingApproval(false)
    }
  }

  const [postingNow, setPostingNow] = useState(false)
  const [showScheduleModal, setShowScheduleModal] = useState(false)
  const [scheduleDateTime, setScheduleDateTime] = useState('')
  const [scheduling, setScheduling] = useState(false)

  const handleOpenScheduleModal = () => {
    const tomorrow = new Date()
    tomorrow.setDate(tomorrow.getDate() + 1)
    tomorrow.setHours(10, 0, 0, 0)
    const localIso = new Date(tomorrow.getTime() - tomorrow.getTimezoneOffset() * 60000)
      .toISOString()
      .slice(0, 16)
    setScheduleDateTime(localIso)
    setShowScheduleModal(true)
  }

  const handleConfirmSchedule = async () => {
    if (!scheduleDateTime) {
      toast.error('Please select a date and time.')
      return
    }
    if (selectedPlatforms.length === 0) {
      toast.error('Please select at least one platform to schedule.')
      return
    }
    if (!variantSessionData || !selectedVariantId) return

    setScheduling(true)
    try {
      let postId = savedPostId
      const isCarousel = variantSessionData.generation_mode === 'carousel'
      const effectiveIds = isCarousel
        ? variantSessionData.variants.map(v => v.id)
        : (selectedVariantIds.length > 0 ? selectedVariantIds : [selectedVariantId])
      const selRes = await selectSessionVariant({
        variant_id: selectedVariantId,
        variant_ids: effectiveIds,
        session_id: variantSessionData.session_id,
        adjusted_caption: captionText,
        adjusted_hashtags: hashtagsList,
        target_platform: activePlatformTab,
        platform_copies: platformCopies,
        selected_platforms: selectedPlatforms,
        generation_mode: variantSessionData.generation_mode
      })
      if (selRes?.post_id) {
        postId = selRes.post_id
        setSavedPostId(selRes.post_id)
      }

      const activeVar = variantSessionData.variants.find(v => v.id === selectedVariantId)
      const batchRes = await api.post('/calendar/posts/batch', {
        platforms: selectedPlatforms,
        caption: captionText,
        hashtags: hashtagsList,
        media_url: selRes?.image_url || selectedVariantImage || activeVar?.image_url || null,
        scheduled_at: new Date(scheduleDateTime).toISOString(),
        status: 'Scheduled',
        post_id: postId || undefined,
        platform_copies: platformCopies
      })

      const count = batchRes.data?.count || 0
      const discMsgs: string[] = batchRes.data?.disconnected_messages || []
      if (count > 0) {
        toast.success(`Scheduled across ${count} platform(s)!`)
      }
      if (discMsgs.length > 0) {
        discMsgs.forEach(m => toast.error(m, { duration: 6000 }))
      }
      setShowScheduleModal(false)
    } catch (err: any) {
      const msg = err.response?.data?.detail?.message || err.response?.data?.detail || 'Failed to schedule content.'
      toast.error(msg)
    } finally {
      setScheduling(false)
    }
  }

  const handlePostNow = async () => {
    if (!variantSessionData || !selectedVariantId) return
    if (selectedPlatforms.length === 0) {
      toast.error('Please select at least one platform to publish.')
      return
    }
    setPostingNow(true)
    try {
      const isCarousel = variantSessionData.generation_mode === 'carousel'
      const effectiveIds = isCarousel
        ? variantSessionData.variants.map(v => v.id)
        : (selectedVariantIds.length > 0 ? selectedVariantIds : [selectedVariantId])
      const res = await api.post('/sessions/post-now', {
        variant_id: selectedVariantId,
        variant_ids: effectiveIds,
        session_id: variantSessionData.session_id,
        adjusted_caption: captionText,
        adjusted_hashtags: hashtagsList,
        target_platform: activePlatformTab,
        platform_copies: platformCopies,
        selected_platforms: selectedPlatforms,
        generation_mode: variantSessionData.generation_mode
      })

      const data = res.data
      if (data.published_platforms && data.published_platforms.length > 0) {
        toast.success(`🚀 Published live to ${data.published_platforms.join(', ')}!`)
      }
      if (data.disconnected_messages && data.disconnected_messages.length > 0) {
        data.disconnected_messages.forEach((m: string) => toast.error(m, { duration: 6000 }))
      } else if (data.skipped_disconnected && data.skipped_disconnected.length > 0) {
        toast.error(`Your ${data.skipped_disconnected.join(', ')} account is not connected. Please connect it before publishing.`, { duration: 6000 })
      }
      if ((!data.published_platforms || data.published_platforms.length === 0) && (!data.disconnected_messages || data.disconnected_messages.length === 0)) {
        toast.error(data.message || 'No connected platforms available to post.')
      }

      if (typeof window !== 'undefined') {
        window.dispatchEvent(new CustomEvent('brandflux:credits_updated'))
      }
    } catch (err: any) {
      const msg = err.response?.data?.detail?.message || err.response?.data?.detail || 'Failed to publish post live.'
      toast.error(msg)
    } finally {
      setPostingNow(false)
    }
  }


  // ─── Regenerate Single Variant / More Like This ────────────────────────────
  const handleRegenerateVariant = async (variant: SessionVariantItem, moreLikeThis: boolean = false) => {
    if (!variantSessionData) return
    setRegeneratingId(variant.id)
    toast.loading(moreLikeThis ? 'Creating variation inspired by this...' : 'Regenerating variant...', { id: 'regen' })

    try {
      const styleDirection = moreLikeThis
        ? `${variant.style_direction}, refined variation with subtle compositional enhancements`
        : variant.style_direction

      const res = await regenerateSingleVariant({
        session_id: variantSessionData.session_id,
        variant_id: variant.id,
        style_direction: styleDirection,
        reference_context: referenceContext,
        target_platform: activePlatformTab,
        selected_platforms: selectedPlatforms,
        resolution: selectedResolution
      })

      if (res?.variant) {
        setVariantSessionData(prev => {
          if (!prev) return prev
          const updated = prev.variants.map(v => v.id === variant.id ? { ...res.variant, id: variant.id, variant_index: v.variant_index } : v)
          return { ...prev, variants: updated }
        })
        toast.success(moreLikeThis ? 'New variation created!' : 'Variant regenerated!', { id: 'regen' })
      }
    } catch (err: any) {
      toast.error('Failed to regenerate variant', { id: 'regen' })
    } finally {
      setRegeneratingId(null)
    }
  }

  // ─── Open Editable Image Modal ─────────────────────────────────────────────
  const handleOpenEditImageModal = (variant: SessionVariantItem) => {
    setEditingVariant(variant)
    setEditImgMode('ai_edit')
    setEditImgInstruction('')
    setEditImgHeadline((variant.headline || '').replace(/^\s*slide\s*\d+\s*[:\-–—.]*\s*/i, ''))
    setEditImgSubtext(variant.slide_prompt || variant.style_direction || '')
    setEditImgCta(variant.call_to_action || 'Get in Touch')
    setEditImgWebsite(brandWebsiteDefault)
    setEditImgEmail(brandEmailDefault)
    setEditImgPhone('')
  }

  const handleApplyImageEdit = async () => {
    if (!editingVariant || !variantSessionData) return
    setIsApplyingImageEdit(true)
    toast.loading('Applying edits to image...', { id: 'edit-img' })
    try {
      const res = await editGeneratedImage({
        session_id: variantSessionData.session_id,
        variant_id: editingVariant.id,
        post_id: savedPostId || undefined,
        image_url: editingVariant.image_url,
        edit_instruction: editImgInstruction.trim() || undefined,
        edit_mode: editImgMode,
        headline: editImgHeadline.trim() || undefined,
        subtext: editImgSubtext.trim() || undefined,
        cta: editImgCta.trim() || undefined,
        website_url: editImgWebsite.trim(),
        contact_email: editImgEmail.trim(),
        phone_number: editImgPhone.trim(),
        target_platform: activePlatformTab
      })
      if (res?.image_url) {
        const newUrl = res.image_url
        setVariantSessionData(prev => {
          if (!prev) return prev
          const updated = prev.variants.map(v =>
            v.id === editingVariant.id
              ? { ...v, image_url: newUrl, headline: editImgHeadline.trim() || v.headline }
              : v
          )
          return {
            ...prev,
            variants: updated,
            ordered_image_urls: updated.map(u => u.image_url)
          }
        })
        if (selectedVariantId === editingVariant.id || variantSessionData.variants[activeCarouselIndex]?.id === editingVariant.id) {
          setSelectedVariantImage(newUrl)
        }
        toast.success('Image edited and updated!', { id: 'edit-img' })
        setEditingVariant(null)
      }
    } catch (err: any) {
      toast.error(err.response?.data?.detail || 'Failed to edit image', { id: 'edit-img' })
    } finally {
      setIsApplyingImageEdit(false)
    }
  }

  // Download Single Image
  const handleDownloadSelected = async () => {
    if (!selectedVariantImage) return
    try {
      const res = await fetch(resolveMediaUrl(selectedVariantImage))
      const blob = await res.blob()
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `brandflux_${activePlatformTab}_${Date.now()}.png`
      document.body.appendChild(a)
      a.click()
      document.body.removeChild(a)
      URL.revokeObjectURL(url)
      toast.success('Downloaded image! 🎉')
    } catch (e) {
      toast.error('Download failed. Right click image to save.')
    }
  }

  return (
    <div className="w-full max-w-6xl mx-auto space-y-6 min-w-0">
      <div className="w-full min-w-0">

        {/* ═══════════════════════════════════════════════════════════════════ */}
        {/* PHASE 1: INPUT STEP (Check-in, Reference Area, Mode Picker)          */}
        {/* ═══════════════════════════════════════════════════════════════════ */}
        {phase === 1 && (
          <motion.div
            initial={{ opacity: 0, y: 15 }}
            animate={{ opacity: 1, y: 0 }}
            className="space-y-8 py-6"
          >
            {/* Header Title & Credits Indicator */}
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-border pb-6">
              <div>
                <span className="px-3 py-1 rounded-full bg-primary/20 border border-primary/40 text-primary-light text-xs font-bold uppercase tracking-wider inline-flex items-center gap-1.5">
                  <Sparkles className="h-3.5 w-3.5" />
                  Enhanced Session Studio
                </span>
                <h1 className="text-2xl sm:text-3xl md:text-4xl font-black tracking-tight mt-2 text-text break-words">
                  Create Content for <span className="text-accent">{businessName}</span>
                </h1>
                <p className="text-muted text-xs sm:text-sm mt-1 break-words">
                  Combine free-text direction with photo references and AI styling.
                </p>
              </div>

              {/* Credits Badge (Hidden for Admin-Created Unlimited Free Accounts) */}
              {!isUnlimitedAccount && (
                <div className="bg-surface border border-border p-3.5 rounded-2xl flex items-center gap-3 self-start sm:self-auto shadow-sm">
                  <div className="h-9 w-9 rounded-xl bg-accent/15 border border-accent/30 text-accent flex items-center justify-center font-black">
                    <Zap className="h-4.5 w-4.5" />
                  </div>
                  <div>
                    <p className="text-[11px] font-bold text-muted uppercase tracking-wider">Post Credits</p>
                    <p className="text-sm font-black text-text">
                      <span className="text-accent">{creditsRemaining}</span> left <span className="text-muted font-normal text-xs">({planName} plan)</span>
                    </p>
                  </div>
                </div>
              )}
            </div>

            {/* Smart Check-in Selection Card */}
            <div className="bg-surface border border-border rounded-2xl sm:rounded-3xl p-4 sm:p-6 md:p-8 space-y-5 sm:space-y-6 w-full min-w-0">
              <div className="space-y-1">
                <h2 className="text-xl font-extrabold text-text flex items-center gap-2">
                  <span>1. Today&apos;s Focus &amp; Highlights</span>
                </h2>
                <p className="text-xs text-muted">Choose your focus mode for today&apos;s content generation.</p>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {/* Option: Normal Day */}
                <button
                  type="button"
                  onClick={() => setSpecialMode('normal')}
                  className={`p-4 sm:p-5 rounded-2xl border text-left transition-all duration-200 flex flex-col justify-between min-h-[120px] sm:h-36 ${specialMode === 'normal'
                      ? 'border-accent bg-surface-secondary text-text ring-1 ring-accent shadow-accent-glow/20'
                      : 'bg-surface-secondary/40 border-border hover:border-border-light'
                    }`}
                >
                  <div className="h-9 w-9 rounded-xl bg-surface border border-border flex items-center justify-center text-accent">
                    <Zap className="h-4.5 w-4.5" />
                  </div>
                  <div>
                    <p className="font-extrabold text-base text-text">Standard Strategic Focus</p>
                    <p className="text-xs text-muted font-medium mt-0.5">Let AI balance educational &amp; engaging brand pillars.</p>
                  </div>
                </button>

                {/* Option: Special Day */}
                <button
                  type="button"
                  onClick={() => setSpecialMode('special')}
                  className={`p-4 sm:p-5 rounded-2xl border text-left transition-all duration-200 flex flex-col justify-between min-h-[120px] sm:h-36 ${specialMode === 'special'
                      ? 'border-accent bg-surface-secondary text-text ring-1 ring-accent shadow-accent-glow/20'
                      : 'bg-surface-secondary/40 border-border hover:border-border-light'
                    }`}
                >
                  <div className="h-9 w-9 rounded-xl bg-surface border border-border flex items-center justify-center text-accent">
                    <Megaphone className="h-4.5 w-4.5" />
                  </div>
                  <div>
                    <p className="font-extrabold text-base text-text">Special Event / Promotion</p>
                    <p className="text-xs text-muted font-medium mt-0.5">Sale, product launch, discount, or custom milestone.</p>
                  </div>
                </button>
              </div>

              {/* Special details input */}
              {specialMode === 'special' && (
                <motion.div
                  initial={{ opacity: 0, height: 0 }}
                  animate={{ opacity: 1, height: 'auto' }}
                  className="space-y-2 pt-2"
                >
                  <label className="text-xs font-bold text-muted uppercase tracking-wider pl-1">
                    Special Offer or Event Details:
                  </label>
                  <textarea
                    value={specialDetails}
                    onChange={e => setSpecialDetails(e.target.value)}
                    placeholder="e.g. Flash 20% discount on summer collection with code SUMMER20, valid this weekend only..."
                    rows={2}
                    className="w-full bg-surface-secondary border border-border rounded-xl px-4 py-3 text-sm text-text focus:border-primary focus:ring-1 focus:ring-primary outline-none transition-all placeholder:text-muted"
                  />
                </motion.div>
              )}
            </div>

            {/* ─── REFERENCE AREA (Drag-Drop Images + Context Box) ───────────── */}
            <div className="bg-surface border border-border rounded-2xl sm:rounded-3xl p-4 sm:p-6 md:p-8 space-y-5 sm:space-y-6 w-full min-w-0">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                <div>
                  <h2 className="text-xl font-extrabold text-text flex items-center gap-2">
                    <ImageIcon className="h-5 w-5 text-accent" />
                    <span>2. Reference Input (Optional)</span>
                  </h2>
                  <p className="text-xs text-muted mt-0.5">
                    Works seamlessly with: <strong>text only</strong>, <strong>image only</strong>, or <strong>image + text</strong>.
                  </p>
                </div>
                <span className="text-xs font-bold px-3 py-1 rounded-full bg-surface-secondary text-muted border border-border self-start sm:self-auto">
                  {referenceImages.length} / 3 images uploaded
                </span>
              </div>

              {/* Drag & Drop Upload Zone */}
              <div
                onDragOver={(e) => { e.preventDefault(); setIsDragging(true) }}
                onDragLeave={() => setIsDragging(false)}
                onDrop={(e) => {
                  e.preventDefault()
                  setIsDragging(false)
                  if (e.dataTransfer.files) handleFilesAdded(e.dataTransfer.files)
                }}
                onClick={() => fileInputRef.current?.click()}
                className={`border-2 border-dashed rounded-2xl p-6 sm:p-8 text-center cursor-pointer transition-all ${isDragging
                    ? 'border-accent bg-accent/10 scale-[1.01]'
                    : 'border-border hover:border-primary hover:bg-surface-secondary/50'
                  }`}
              >
                <input
                  type="file"
                  ref={fileInputRef}
                  onChange={(e) => { if (e.target.files) handleFilesAdded(e.target.files) }}
                  multiple
                  accept="image/jpeg,image/png,image/webp"
                  className="hidden"
                />
                <div className="flex flex-col items-center justify-center space-y-2">
                  <div className="h-12 w-12 rounded-2xl bg-surface-secondary border border-border flex items-center justify-center text-primary-light">
                    <Upload className="h-6 w-6" />
                  </div>
                  <p className="text-sm font-bold text-text">
                    Drag and drop up to 3 images here, or <span className="text-accent underline underline-offset-4">browse</span>
                  </p>
                  <p className="text-xs text-muted">
                    Supports JPG, PNG, WebP (max 8MB per file). EXIF data stripped for privacy.
                  </p>
                </div>
              </div>

              {/* Uploaded Images List with Mode Selector ("Use my photo" vs "Style inspiration") */}
              {referenceImages.length > 0 && (
                <div className="space-y-3">
                  <p className="text-xs font-bold uppercase tracking-wider text-muted">Configure Image Modes:</p>
                  <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-3 sm:gap-4">
                    {referenceImages.map((item, idx) => (
                      <div
                        key={item.id}
                        className="p-3.5 rounded-2xl bg-surface-secondary border border-border space-y-3 relative group"
                      >
                        {/* Thumbnail & Remove button */}
                        <div className="relative rounded-xl overflow-hidden aspect-video bg-black/40 border border-border flex items-center justify-center">
                          <img
                            src={item.preview}
                            alt={item.filename || `Reference ${idx + 1}`}
                            className="w-full h-full object-cover"
                          />
                          <button
                            type="button"
                            onClick={(e) => { e.stopPropagation(); handleRemoveImage(item.id) }}
                            className="absolute top-2 right-2 h-7 w-7 rounded-lg bg-black/75 hover:bg-danger text-white flex items-center justify-center transition"
                            title="Remove image"
                          >
                            <X className="h-4 w-4" />
                          </button>
                          {item.uploading && (
                            <div className="absolute inset-0 bg-black/60 flex items-center justify-center gap-2 text-xs font-bold text-accent">
                              <Loader2 className="h-4 w-4 animate-spin" />
                              <span>Uploading...</span>
                            </div>
                          )}
                        </div>

                        {/* Mode Selector */}
                        <div className="space-y-1.5">
                          <p className="text-[11px] font-bold text-muted">Reference Mode:</p>
                          <div className="grid grid-cols-2 gap-1.5 text-xs font-bold">
                            <button
                              type="button"
                              onClick={() => handleModeChange(item.id, 'use_photo')}
                              className={`py-1.5 px-2 rounded-lg border text-center transition ${item.mode === 'use_photo'
                                  ? 'bg-primary text-white border-primary shadow-glow'
                                  : 'bg-surface text-muted border-border hover:text-text'
                                }`}
                            >
                              Use My Photo
                            </button>
                            <button
                              type="button"
                              onClick={() => handleModeChange(item.id, 'style_inspiration')}
                              className={`py-1.5 px-2 rounded-lg border text-center transition ${item.mode === 'style_inspiration'
                                  ? 'bg-accent text-black border-accent font-extrabold shadow-accent-glow'
                                  : 'bg-surface text-muted border-border hover:text-text'
                                }`}
                            >
                              Style Insp.
                            </button>
                          </div>
                          <p className="text-[10px] text-muted leading-tight pt-0.5">
                            {item.mode === 'use_photo'
                              ? 'Preserves the actual product/subject in design.'
                              : 'Matches look & mood, without copying logos/faces.'}
                          </p>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Free-text Context Box */}
              <div className="space-y-2">
                <label className="text-xs font-bold text-muted uppercase tracking-wider pl-1">
                  Context / What should this post be about? (Optional)
                </label>
                <textarea
                  value={referenceContext}
                  onChange={(e) => setReferenceContext(e.target.value)}
                  placeholder="e.g. Highlight our new eco-friendly packaging, focus on sustainability benefits, showcase customer reviews, or keep it minimal and modern..."
                  rows={3}
                  className="w-full bg-surface-secondary border border-border rounded-xl px-4 py-3 text-sm text-text focus:border-primary focus:ring-1 focus:ring-primary outline-none transition-all placeholder:text-muted"
                />
              </div>
            </div>

            {/* ─── GENERATION MODE SELECTOR (Mode 1: Single Image vs Mode 2: Multi-Slide Carousel) ─── */}
            <div className="bg-surface border border-border rounded-2xl sm:rounded-3xl p-4 sm:p-6 md:p-8 space-y-5 sm:space-y-6 w-full min-w-0">
              <div className="space-y-1">
                <h2 className="text-xl font-extrabold text-text flex items-center gap-2">
                  <Layers className="h-5 w-5 text-accent" />
                  <span>3. Content Generation Mode</span>
                </h2>
                <p className="text-xs text-muted">
                  Choose between a standard single-image post (2 design variants) or a swipeable multi-slide carousel post.
                </p>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {/* Mode 1: Single Image (Default) */}
                <button
                  type="button"
                  onClick={() => setGenerationMode('single')}
                  className={`p-4 sm:p-5 rounded-2xl border text-left transition-all duration-200 flex flex-col justify-between min-h-[125px] ${
                    generationMode === 'single'
                      ? 'border-accent bg-surface-secondary text-text ring-1 ring-accent shadow-accent-glow/20'
                      : 'bg-surface-secondary/40 border-border hover:border-border-light'
                  }`}
                >
                  <div className="flex items-center justify-between w-full">
                    <div className="h-9 w-9 rounded-xl bg-surface border border-border flex items-center justify-center text-accent">
                      <ImageIcon className="h-4.5 w-4.5" />
                    </div>
                    <span className={`px-2.5 py-0.5 rounded-full text-[10px] font-extrabold uppercase tracking-wider ${
                      generationMode === 'single'
                        ? 'bg-accent text-black'
                        : 'bg-surface border border-border text-muted'
                    }`}>
                      Mode 1 • Default
                    </span>
                  </div>
                  <div className="mt-3">
                    <p className="font-extrabold text-base text-text">Single Image (Default)</p>
                    <p className="text-xs text-muted font-medium mt-0.5">
                      Generates 2 image variants for your post so you can choose your preferred design.
                    </p>
                  </div>
                </button>

                {/* Mode 2: Multi-Slide Carousel */}
                <button
                  type="button"
                  onClick={() => setGenerationMode('carousel')}
                  className={`p-4 sm:p-5 rounded-2xl border text-left transition-all duration-200 flex flex-col justify-between min-h-[125px] ${
                    generationMode === 'carousel'
                      ? 'border-accent bg-surface-secondary text-text ring-1 ring-accent shadow-accent-glow/20'
                      : 'bg-surface-secondary/40 border-border hover:border-border-light'
                  }`}
                >
                  <div className="flex items-center justify-between w-full">
                    <div className="h-9 w-9 rounded-xl bg-surface border border-border flex items-center justify-center text-accent">
                      <Layers className="h-4.5 w-4.5" />
                    </div>
                    <span className={`px-2.5 py-0.5 rounded-full text-[10px] font-extrabold uppercase tracking-wider ${
                      generationMode === 'carousel'
                        ? 'bg-accent text-black'
                        : 'bg-surface border border-border text-muted'
                    }`}>
                      Mode 2 • Multi-Slide
                    </span>
                  </div>
                  <div className="mt-3">
                    <p className="font-extrabold text-base text-text">Multi-Slide Carousel</p>
                    <p className="text-xs text-muted font-medium mt-0.5">
                      Generate a complete swipeable carousel with individual instructions for each slide.
                    </p>
                  </div>
                </button>
              </div>

              {/* Multi-Slide Carousel Configuration Panel */}
              {generationMode === 'carousel' && (
                <motion.div
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  className="p-4 sm:p-6 rounded-2xl bg-surface-secondary/70 border border-border space-y-5"
                >
                  {/* Slide Count Picker */}
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-border pb-4">
                    <div>
                      <label className="text-xs font-extrabold uppercase tracking-wider text-text block">
                        Number of Carousel Slides
                      </label>
                      <p className="text-[11px] text-muted mt-0.5">
                        Generates 1 complete carousel post consisting of exactly {slideCount} sequential slides.
                      </p>
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      {[4, 5, 6, 10].map((num) => (
                        <button
                          key={num}
                          type="button"
                          onClick={() => handleSlideCountChange(num)}
                          className={`px-3 py-1.5 rounded-xl text-xs font-extrabold border transition ${
                            slideCount === num
                              ? 'bg-accent text-black border-accent shadow-accent-glow'
                              : 'bg-surface text-muted border-border hover:text-text hover:border-border-light'
                          }`}
                        >
                          {num} Slides
                        </button>
                      ))}
                      <div className="flex items-center gap-1.5 bg-surface border border-border rounded-xl px-2.5 py-1">
                        <span className="text-[11px] font-bold text-muted">Custom:</span>
                        <input
                          type="number"
                          min={2}
                          max={15}
                          value={slideCount}
                          onChange={(e) => handleSlideCountChange(parseInt(e.target.value, 10))}
                          className="w-12 bg-transparent text-xs font-extrabold text-accent text-center focus:outline-none"
                        />
                      </div>
                    </div>
                  </div>

                  {/* Individual Slide Instructions */}
                  <div className="space-y-3">
                    <div className="flex items-center justify-between">
                      <label className="text-xs font-extrabold uppercase tracking-wider text-muted">
                        Individual Slide Instructions ({slideCount} Slides)
                      </label>
                      <span className="text-[11px] text-accent font-semibold">
                        Consistent brand identity across all slides
                      </span>
                    </div>

                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                      {Array.from({ length: slideCount }, (_, idx) => {
                        const slideRole =
                          idx === 0
                            ? 'Cover / Hook'
                            : idx === slideCount - 1
                            ? 'Conclusion & CTA'
                            : `Key Point ${idx}`
                        return (
                          <div
                            key={idx}
                            className="p-3.5 rounded-xl bg-surface border border-border space-y-2 focus-within:border-accent transition"
                          >
                            <div className="flex items-center justify-between">
                              <span className="text-xs font-extrabold text-text flex items-center gap-1.5">
                                <span className="h-5 w-5 rounded-md bg-accent/15 border border-accent/30 text-accent text-[11px] font-black flex items-center justify-center">
                                  {idx + 1}
                                </span>
                                <span>Slide {idx + 1}</span>
                              </span>
                              <span className="text-[10px] font-bold px-2 py-0.5 rounded-md bg-surface-secondary text-muted border border-border">
                                {slideRole}
                              </span>
                            </div>
                            <textarea
                              value={slidePrompts[idx] || ''}
                              onChange={(e) => handleSlidePromptChange(idx, e.target.value)}
                              placeholder={`Slide ${idx + 1}: ${getSlidePlaceholder(idx, slideCount)}`}
                              rows={2}
                              className="w-full bg-surface-secondary/60 border border-border rounded-lg px-3 py-2 text-xs text-text placeholder:text-muted focus:outline-none focus:border-accent transition"
                            />
                          </div>
                        )
                      })}
                    </div>
                  </div>
                </motion.div>
              )}
            </div>

            {/* 4. Image Resolution & Credit Cost Selector */}
            <div className="bg-surface border border-border rounded-2xl sm:rounded-3xl p-4 sm:p-6 md:p-8 space-y-4 w-full min-w-0">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-border pb-4">
                <div>
                  <h2 className="text-xl font-extrabold text-text flex items-center gap-2">
                    <Sliders className="h-5 w-5 text-accent" />
                    <span>4. Output Image Resolution</span>
                  </h2>
                  <p className="text-xs text-muted mt-0.5">
                    1 credit is equivalent to 1K resolution. Select your desired visual resolution below.
                  </p>
                </div>
                {!isUnlimitedAccount && (
                  <span className="px-3 py-1 rounded-full bg-accent/15 border border-accent/30 text-accent text-xs font-extrabold self-start sm:self-auto">
                    Selected Cost: {resolutionCreditCost} Credit{resolutionCreditCost > 1 ? 's' : ''}
                  </span>
                )}
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3.5">
                {[
                  {
                    res: '1K' as const,
                    cost: 1,
                    title: '1K Standard HD',
                    sub: '1,024px • Ideal for daily social feed posts'
                  },
                  {
                    res: '2K' as const,
                    cost: 2,
                    title: '2K Quad HD',
                    sub: '2,048px • Sharp retina detail for brand campaigns'
                  },
                  {
                    res: '4K' as const,
                    cost: 4,
                    title: '4K Ultra HD',
                    sub: '4,096px • Maximum studio clarity & print-grade crispness'
                  }
                ].map((opt) => {
                  const isSupported = isUnlimitedAccount || supportedResolutions.includes(opt.res)
                  const isAffordable = isUnlimitedAccount || creditsRemaining >= opt.cost
                  const isSelected = selectedResolution === opt.res
                  return (
                    <button
                      key={opt.res}
                      type="button"
                      onClick={() => {
                        if (!isSupported) {
                          toast.error(`${opt.res} resolution is not enabled on your current plan.`)
                          return
                        }
                        setSelectedResolution(opt.res)
                      }}
                      className={`p-4 rounded-2xl border text-left transition-all flex flex-col justify-between gap-3 ${
                        isSelected
                          ? 'border-accent bg-accent/10 text-text ring-1 ring-accent shadow-accent-glow/20'
                          : !isSupported
                          ? 'bg-surface-secondary/40 border-border opacity-50 cursor-not-allowed'
                          : 'bg-surface-secondary border-border hover:border-border-light text-text'
                      }`}
                    >
                      <div className="flex items-center justify-between w-full">
                        <span className={`px-2.5 py-0.5 rounded-lg text-xs font-black ${
                          isSelected ? 'bg-accent text-black' : 'bg-surface border border-border text-text'
                        }`}>
                          {opt.res}
                        </span>
                        <span className={`text-xs font-extrabold ${
                          !isAffordable ? 'text-danger' : isSelected ? 'text-accent' : 'text-primary-light'
                        }`}>
                          {isUnlimitedAccount ? 'Included' : `${opt.cost} Credit${opt.cost > 1 ? 's' : ''}`}
                        </span>
                      </div>
                      <div>
                        <p className="font-extrabold text-sm text-text">{opt.title}</p>
                        <p className="text-[11px] text-muted mt-0.5 leading-snug">{opt.sub}</p>
                        {!isAffordable && (
                          <p className="text-[10px] text-danger font-bold mt-1">
                            Requires {opt.cost} credits ({creditsRemaining} available)
                          </p>
                        )}
                      </div>
                    </button>
                  )
                })}
              </div>
            </div>

            {/* 5. Target Social Platforms Selection */}
            <div className="bg-surface border border-border rounded-2xl sm:rounded-3xl p-4 sm:p-6 md:p-8 space-y-4 w-full min-w-0">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-border pb-4">
                <div>
                  <h2 className="text-xl font-extrabold text-text flex items-center gap-2">
                    <span>5. Target Social Platforms</span>
                  </h2>
                  <p className="text-xs text-muted">Check which platforms you want to generate copy and layout for.</p>
                </div>
                <button
                  type="button"
                  onClick={toggleAllPlatforms}
                  className="px-3.5 py-1.5 rounded-xl bg-surface-secondary hover:bg-surface-hover border border-border text-xs font-bold text-accent transition self-start sm:self-auto"
                >
                  {selectedPlatforms.length > 0 ? 'Deselect All' : 'Select Allowed Platforms'}
                </button>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-5 gap-3">
                {[
                  {
                    id: 'linkedin',
                    label: 'LinkedIn',
                    sub: 'Posts & Insights',
                    icon: (
                      <svg className="w-6 h-6 shrink-0" viewBox="0 0 24 24" fill="#0A66C2">
                        <path d="M19 3a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h14m-.5 15.5v-5.3a3.26 3.26 0 0 0-3.26-3.26c-.85 0-1.84.52-2.28 1.3v-1.11h-2.79v8.37h2.79v-4.93c0-.77.62-1.4 1.39-1.4a1.4 1.4 0 0 1 1.4 1.4v4.93h2.75M6.88 8.56a1.68 1.68 0 0 0 1.68-1.68c0-.93-.75-1.69-1.68-1.69a1.69 1.69 0 0 0-1.69 1.69c0 .93.76 1.68 1.69 1.68m1.39 9.94v-8.37H5.5v8.37h2.77z" />
                      </svg>
                    )
                  },
                  {
                    id: 'facebook',
                    label: 'Facebook',
                    sub: 'Page Posts',
                    icon: (
                      <svg className="w-6 h-6 shrink-0" viewBox="0 0 24 24" fill="#1877F2">
                        <path d="M24 12.073c0-6.627-5.373-12-12-12s-12 5.373-12 12c0 5.99 4.388 10.954 10.125 11.854v-8.385H7.078v-3.47h3.047V9.43c0-3.007 1.792-4.669 4.533-4.669 1.312 0 2.686.235 2.686.235v2.953H15.83c-1.491 0-1.956.925-1.956 1.874v2.25h3.328l-.532 3.47h-2.796v8.385C19.612 23.027 24 18.062 24 12.073z" />
                      </svg>
                    )
                  },
                  {
                    id: 'instagram',
                    label: 'Instagram',
                    sub: 'Feed & Visuals',
                    icon: (
                      <svg className="w-6 h-6 shrink-0" viewBox="0 0 24 24">
                        <defs>
                          <radialGradient id="ig-grad-session" cx="20%" cy="100%" r="150%">
                            <stop offset="0%" stopColor="#fdf497" />
                            <stop offset="5%" stopColor="#fdf497" />
                            <stop offset="45%" stopColor="#fd5949" />
                            <stop offset="60%" stopColor="#d6249f" />
                            <stop offset="90%" stopColor="#285AEB" />
                          </radialGradient>
                        </defs>
                        <path fill="url(#ig-grad-session)" d="M12 2.163c3.204 0 3.584.012 4.85.07 3.252.148 4.771 1.691 4.919 4.919.058 1.265.069 1.645.069 4.849 0 3.205-.012 3.584-.069 4.849-.149 3.225-1.664 4.771-4.919 4.919-1.266.058-1.644.07-4.85.07-3.204 0-3.584-.012-4.849-.07-3.26-.149-4.771-1.699-4.919-4.92-.058-1.265-.07-1.644-.07-4.849 0-3.204.013-3.583.07-4.849.149-3.227 1.664-4.771 4.919-4.919 1.266-.057 1.645-.069 4.849-.069zm0-2.163c-3.259 0-3.667.014-4.947.072-4.358.2-6.78 2.618-6.98 6.98-.059 1.281-.073 1.689-.073 4.948 0 3.259.014 3.668.072 4.948.2 4.358 2.618 6.78 6.98 6.98 1.281.058 1.689.072 4.948.072 3.259 0 3.668-.014 4.948-.072 4.354-.2 6.782-2.618 6.979-6.98.059-1.28.073-1.689.073-4.948 0-3.259-.014-3.667-.072-4.947-.196-4.354-2.617-6.78-6.979-6.98-1.281-.059-1.69-.073-4.949-.073zm0 5.838c-3.403 0-6.162 2.759-6.162 6.162s2.759 6.163 6.162 6.163 6.162-2.759 6.162-6.163c0-3.403-2.759-6.162-6.162-6.162zm0 10.162c-2.209 0-4-1.79-4-4 0-2.209 1.791-4 4-4s4 1.791 4 4c0 2.21-1.791 4-4 4zm6.406-11.845c-.796 0-1.441.645-1.441 1.44s.645 1.44 1.441 1.44c.795 0 1.439-.645 1.439-1.44s-.644-1.44-1.439-1.44z" />
                      </svg>
                    )
                  },
                  {
                    id: 'twitter',
                    label: 'X / Twitter',
                    sub: 'Fast Updates',
                    icon: (
                      <svg className="w-5 h-5 shrink-0" viewBox="0 0 24 24" fill="currentColor">
                        <path d="M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 23.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z" />
                      </svg>
                    )
                  },
                  {
                    id: 'tiktok',
                    label: 'TikTok',
                    sub: 'Short Video Copy',
                    icon: (
                      <svg className="w-5 h-5 shrink-0" viewBox="0 0 24 24" fill="currentColor">
                        <path d="M19.59 6.69a4.83 4.83 0 0 1-3.77-4.25V2h-3.45v13.67a2.89 2.89 0 0 1-5.2 1.74 2.89 2.89 0 0 1 2.31-4.64c.298-.002.595.042.88.13V9.4a6.33 6.33 0 0 0-1-.08A6.34 6.34 0 0 0 3 15.66a6.34 6.34 0 0 0 10.82 4.49 6.34 6.34 0 0 0 1.9-4.49V8.41a8.27 8.27 0 0 0 4.84 1.55v-3.27h-.97z" />
                      </svg>
                    )
                  },
                ].map(p => {
                  const isAllowed = isUnlimitedAccount || allowedPlatforms.includes(p.id)
                  const isChecked = isAllowed && selectedPlatforms.includes(p.id)
                  return (
                    <button
                      key={p.id}
                      type="button"
                      onClick={() => togglePlatform(p.id)}
                      className={`p-4 rounded-2xl border text-left transition-all flex flex-col justify-between gap-3 ${
                        !isAllowed
                          ? 'bg-surface-secondary/40 border-border text-muted opacity-65'
                          : isChecked
                          ? 'bg-accent/10 border-accent text-text ring-1 ring-accent/30'
                          : 'bg-surface-secondary border-border text-muted hover:border-border-hover'
                      }`}
                    >
                      <div className="flex items-center justify-between w-full">
                        <div className="flex items-center justify-center h-7 w-7">{p.icon}</div>
                        {!isAllowed ? (
                          <span className="px-1.5 py-0.5 rounded bg-primary/20 text-primary-light border border-primary/30 text-[9px] font-black uppercase">
                            Pro+
                          </span>
                        ) : (
                          <div className={`h-5 w-5 rounded-md flex items-center justify-center border text-xs font-bold transition ${isChecked ? 'bg-accent text-black border-accent' : 'border-muted/40'
                            }`}>
                            {isChecked && '✓'}
                          </div>
                        )}
                      </div>
                      <div>
                        <div className="font-extrabold text-sm text-text">{p.label}</div>
                        <div className="text-[10px] text-muted">
                          {!isAllowed ? 'Upgrade to Pro/Premium' : p.sub}
                        </div>
                      </div>
                    </button>
                  )
                })}
              </div>
            </div>

            {/* Launch Generation Button & Credits Cost Indicator */}
            <div className="pt-2 space-y-2">
              {!isUnlimitedAccount && (
                <div className="flex items-center justify-between px-1 text-xs font-semibold">
                  <span className="text-muted flex items-center gap-1.5">
                    <Zap className="h-3.5 w-3.5 text-accent" />
                    This uses <strong className="text-accent">{resolutionCreditCost} credit{resolutionCreditCost > 1 ? 's' : ''}</strong> ({selectedResolution} resolution), <strong className="text-text">{creditsRemaining} left</strong>
                  </span>
                  {creditsRemaining <= 10 && creditsRemaining > 0 && (
                    <span className="text-amber-400 font-bold text-[11px]">Running low</span>
                  )}
                </div>
              )}

              {!isUnlimitedAccount && creditsRemaining < resolutionCreditCost ? (
                <div className="p-4 rounded-2xl bg-surface border border-accent/40 text-center space-y-2">
                  <p className="text-sm font-bold text-text">
                    {creditsRemaining <= 0
                      ? "You've used all your monthly credits for this billing period."
                      : `${selectedResolution} generation requires ${resolutionCreditCost} credits, and you have ${creditsRemaining} remaining.`}
                  </p>
                  <p className="text-xs text-muted">
                    {creditsRemaining >= 1
                      ? 'Select a lower resolution above (such as 1K for 1 credit) or upgrade your subscription plan.'
                      : 'Upgrade your subscription plan to receive more monthly credits.'}
                  </p>
                  <button
                    type="button"
                    onClick={() => router.push('/pricing')}
                    className="w-full bg-accent hover:bg-accent-hover text-black font-extrabold py-3 px-4 rounded-xl text-sm transition shadow-accent-glow"
                  >
                    View Subscription Plans
                  </button>
                </div>
              ) : (
                <button
                  type="button"
                  onClick={executeVariantGeneration}
                  disabled={isGenerating}
                  className="w-full bg-accent hover:bg-accent-hover text-black font-extrabold py-4 px-6 rounded-2xl text-base flex items-center justify-center gap-2 active:scale-[0.98] transition shadow-accent-glow disabled:opacity-50"
                >
                  {isGenerating ? (
                    <>
                      <Loader2 className="animate-spin h-5 w-5" />
                      <span>
                        {generationMode === 'carousel'
                          ? `Generating ${slideCount}-Slide Carousel (${selectedResolution})...`
                          : `Generating ${selectedResolution} Variants...`}
                      </span>
                    </>
                  ) : (
                    <>
                      <Sparkles className="h-5 w-5" />
                      <span>
                        {generationMode === 'carousel'
                          ? `Generate ${selectedResolution} Carousel (${slideCount} Slides • ${isUnlimitedAccount ? 'Free' : `${resolutionCreditCost} Cr`})`
                          : `Generate ${selectedResolution} Posts (2 Designs • ${isUnlimitedAccount ? 'Free' : `${resolutionCreditCost} Cr`})`}
                      </span>
                      <ArrowRight className="h-4 w-4 ml-1" />
                    </>
                  )}
                </button>
              )}
            </div>
          </motion.div>
        )}

        {/* ═══════════════════════════════════════════════════════════════════ */}
        {/* PHASE 2: PROGRESS BAR WITH SKELETON                                */}
        {/* ═══════════════════════════════════════════════════════════════════ */}
        {phase === 2 && (
          <div className="min-h-[70vh] flex flex-col items-center justify-center text-center space-y-8 px-4">
            <motion.div
              key={progress}
              initial={{ scale: 0.9, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              className="text-7xl sm:text-8xl font-black tabular-nums text-accent"
            >
              {progress}%
            </motion.div>

            <motion.p
              key={progressLabel}
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              className="text-text font-bold text-lg max-w-md"
            >
              {progressLabel}
            </motion.p>

            <div className="w-full max-w-md h-2 bg-surface-secondary border border-border rounded-full overflow-hidden">
              <motion.div
                className="h-full rounded-full bg-accent"
                initial={{ width: '0%' }}
                animate={{ width: `${progress}%` }}
                transition={{ duration: 0.7, ease: 'easeInOut' }}
              />
            </div>

            <div className="flex gap-2">
              {PROGRESS_STAGES.map((s, i) => (
                <div
                  key={i}
                  className={`h-2 w-2 rounded-full transition-all duration-300 ${progress >= s.pct ? 'bg-accent scale-125' : 'bg-surface-secondary border border-border'
                    }`}
                />
              ))}
            </div>

            <button
              type="button"
              onClick={() => {
                progressTimersRef.current.forEach(clearTimeout)
                setPhase(1)
                setIsGenerating(false)
                toast('Generation canceled', { icon: '↩️' })
              }}
              className="mt-4 px-4 py-2 rounded-xl text-xs font-semibold text-muted hover:text-text bg-surface-secondary/50 hover:bg-surface-secondary border border-border transition-all"
            >
              Cancel & Return to Inputs
            </button>
          </div>
        )}

        {/* ═══════════════════════════════════════════════════════════════════ */}
        {/* PHASE 3: RESULTS UI (Variant Grid, Full Preview, Select, Regens)    */}
        {/* ═══════════════════════════════════════════════════════════════════ */}
        {phase === 3 && variantSessionData && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            className="space-y-8 py-6"
          >
            {/* Header with Theme, Credits & Action Buttons */}
            <div className="flex flex-col md:flex-row md:items-end justify-between gap-6 border-b border-border pb-6">
              <div>
                {variantSessionData.generation_status === 'failed' || variantSessionData.variants?.every(v => v.source === 'fallback') ? (
                  <span className="text-amber-400 font-bold uppercase tracking-wider text-xs flex items-center gap-1.5">
                    <AlertTriangle className="h-4 w-4 text-amber-400" />
                    AI Generation Failed (Local Emergency Templates Shown)
                  </span>
                ) : (
                  <span className="text-success font-bold uppercase tracking-wider text-xs flex items-center gap-1.5">
                    <CheckCircle className="h-4 w-4 text-success" />
                    Variants Generated Successfully
                  </span>
                )}
                <h1 className="text-3xl font-black mt-1 tracking-tight text-text">
                  {variantSessionData.session_theme || "Today's Content"}
                </h1>
                <p className="text-muted text-sm font-medium mt-0.5">
                  Select your favorite variant below. Only the selected variant will be saved to your post history and calendar.
                </p>
              </div>

              <div className="flex flex-wrap sm:flex-nowrap items-center gap-2 sm:gap-3 w-full sm:w-auto">
                <button
                  type="button"
                  onClick={() => executeVariantGeneration()}
                  disabled={isGenerating}
                  className="flex-1 sm:flex-initial flex items-center justify-center gap-2 bg-surface-secondary border border-border hover:border-primary px-3 sm:px-4 py-2.5 rounded-xl font-bold text-xs text-text transition min-h-[40px]"
                >
                  <RotateCcw className="h-3.5 w-3.5 text-accent" />
                  <span>Regenerate All</span>
                </button>
                <button
                  type="button"
                  onClick={() => setPhase(1)}
                  className="flex-1 sm:flex-initial flex items-center justify-center gap-2 bg-surface border border-border px-3 sm:px-4 py-2.5 rounded-xl hover:bg-surface-secondary font-bold text-xs text-text transition min-h-[40px]"
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  <span>New Session</span>
                </button>
                <button
                  type="button"
                  onClick={() => router.push('/calendar')}
                  className="w-full sm:w-auto flex items-center justify-center gap-2 bg-accent hover:bg-accent-hover text-black px-4 py-2.5 rounded-xl font-extrabold text-xs transition shadow-accent-glow min-h-[40px]"
                >
                  <Calendar className="h-3.5 w-3.5" />
                  <span>View Calendar</span>
                </button>
              </div>
            </div>



            {/* ─── VARIANTS / CAROUSEL SLIDES GRID ─────────── */}
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Layers className="h-4 w-4 text-accent" />
                  <h2 className="text-lg font-black text-text">
                    {variantSessionData.generation_mode === 'carousel'
                      ? `Carousel Slides (${variantSessionData.variants.length} Slides in Sequence)`
                      : `Image Variants (${variantSessionData.variants.length})`}
                  </h2>
                </div>
                <div className="flex items-center gap-3">
                  {variantSessionData.generation_mode === 'carousel' ? (
                    <span className="text-xs text-muted">
                      Complete <strong className="text-accent">{variantSessionData.variants.length}-slide carousel</strong> selected as a single swipeable post
                    </span>
                  ) : (
                    <>
                      {variantSessionData.variants.length > 1 && (
                        <button
                          type="button"
                          onClick={handleSelectBothVariants}
                          disabled={savingSelection}
                          className={`px-3 py-1.5 rounded-xl text-xs font-extrabold border transition flex items-center gap-1.5 ${
                            selectedVariantIds.length >= 2
                              ? 'bg-accent text-black border-accent shadow-accent-glow'
                              : 'bg-surface-secondary text-text border-border hover:border-accent'
                          }`}
                        >
                          <Check className="h-3.5 w-3.5" />
                          <span>{selectedVariantIds.length >= 2 ? 'Both Selected (Side-by-Side)' : 'Select Both (Side-by-Side)'}</span>
                        </button>
                      )}
                      <span className="text-xs text-muted">
                        Select one or both variants • <strong className="text-accent">Lime border</strong> = active
                      </span>
                    </>
                  )}
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
                {variantSessionData.variants.map((v, slideIdx) => {
                  const isCarousel = variantSessionData.generation_mode === 'carousel'
                  const isSelected = isCarousel
                    ? true
                    : (selectedVariantIds.includes(v.id) || v.id === selectedVariantId)
                  const isRegenerating = regeneratingId === v.id

                  return (
                    <motion.div
                      key={v.id}
                      whileHover={{ scale: 1.01 }}
                      onClick={() => {
                        if (isCarousel) {
                          setActiveCarouselIndex(slideIdx)
                          setSelectedVariantImage(v.image_url)
                        } else {
                          handleSelectVariant(v, false)
                        }
                      }}
                      className={`relative rounded-3xl p-4 transition-all duration-200 cursor-pointer flex flex-col justify-between border ${isSelected
                          ? 'border-accent bg-surface-secondary shadow-accent-glow ring-2 ring-accent'
                          : 'border-border bg-surface hover:border-border-light'
                        }`}
                    >
                      {/* Active Selection Badge & Multi-Select Toggle */}
                      <div className="absolute top-6 left-6 right-6 z-10 flex items-center justify-between pointer-events-none">
                        {isCarousel ? (
                          <div className="px-2.5 py-1 rounded-full bg-accent text-black font-black text-[11px] flex items-center gap-1 shadow-lg">
                            <span>Slide {v.slide_number || slideIdx + 1} of {variantSessionData.variants.length}</span>
                          </div>
                        ) : isSelected ? (
                          <div className="px-2.5 py-1 rounded-full bg-accent text-black font-black text-[11px] flex items-center gap-1 shadow-lg">
                            <Check className="h-3.5 w-3.5 stroke-[3]" />
                            Selected
                          </div>
                        ) : <div />}
                        {!isCarousel && (
                          <button
                            type="button"
                            onClick={(e) => { e.stopPropagation(); handleSelectVariant(v, true) }}
                            className={`pointer-events-auto px-2 py-1 rounded-lg text-[10px] font-bold border transition ${
                              isSelected
                                ? 'bg-black/80 text-accent border-accent'
                                : 'bg-black/75 text-white border-white/20 hover:border-accent'
                            }`}
                            title="Toggle multi-select (include in side-by-side post)"
                          >
                            {isSelected ? '✓ In Post' : '+ Add to Post'}
                          </button>
                        )}
                      </div>

                      {/* Image Preview & Full Screen Action */}
                      <div className="space-y-3">
                        <div className="relative rounded-2xl overflow-hidden aspect-square bg-surface-secondary border border-border group">
                          {isRegenerating ? (
                            <div className="w-full h-full flex flex-col items-center justify-center gap-2 bg-surface">
                              <Loader2 className="h-6 w-6 text-accent animate-spin" />
                              <span className="text-xs font-bold text-muted">Regenerating...</span>
                            </div>
                          ) : (
                            <>
                              <img
                                src={resolveMediaUrl(v.image_url)}
                                alt={v.variant_label}
                                className="w-full h-full object-cover transition duration-300 group-hover:scale-105"
                              />
                              {v.source === 'fallback' && (
                                <div
                                  onClick={(e) => { e.stopPropagation(); handleRegenerateVariant(v, false) }}
                                  className="absolute bottom-2 left-2 right-2 z-10 p-2.5 rounded-xl bg-black/90 hover:bg-black/95 border border-amber-500/50 text-amber-300 font-bold text-[10px] shadow-xl transition cursor-pointer backdrop-blur-md space-y-1"
                                  title={v.error || "AI generation failed, tap to retry"}
                                >
                                  <div className="flex items-center gap-1.5 text-amber-400 font-extrabold">
                                    <AlertTriangle className="h-3.5 w-3.5 flex-shrink-0" />
                                    <span>AI Generation Failed (Tap to Retry)</span>
                                  </div>
                                  {v.error && (
                                    <p className="text-[10px] text-muted line-clamp-2 leading-tight font-mono">
                                      {v.error}
                                    </p>
                                  )}
                                </div>
                              )}
                              <div className="absolute inset-0 bg-black/60 opacity-0 group-hover:opacity-100 transition-opacity flex items-center justify-center gap-2">
                                <button
                                  type="button"
                                  onClick={(e) => { e.stopPropagation(); setPreviewImageUrl(v.image_url) }}
                                  className="p-2 rounded-xl bg-surface border border-border text-text hover:bg-surface-secondary text-xs font-bold flex items-center gap-1 shadow-xl"
                                >
                                  <Eye className="h-3.5 w-3.5 text-primary-light" /> Preview
                                </button>
                              </div>
                            </>
                          )}
                        </div>

                        {/* Variant Info */}
                        <div>
                          <p className="font-extrabold text-sm text-text">{v.variant_label}</p>
                          <p className="text-[11px] text-muted line-clamp-1 mt-0.5">{v.style_direction}</p>
                        </div>
                      </div>

                      {/* Variant Actions */}
                      <div className="pt-4 border-t border-border mt-4 flex flex-wrap items-center justify-between gap-1.5">
                        <button
                          type="button"
                          onClick={(e) => { e.stopPropagation(); handleOpenEditImageModal(v) }}
                          disabled={isRegenerating}
                          className="px-2.5 py-1.5 rounded-lg bg-blue-500/15 border border-blue-500/30 hover:bg-blue-500/25 text-[11px] font-bold text-blue-400 flex items-center gap-1 transition"
                          title="Edit text, website, phone number, or visual elements on this image"
                        >
                          <Edit3 className="h-3 w-3" />
                          Edit Image
                        </button>
                        <button
                          type="button"
                          onClick={(e) => { e.stopPropagation(); handleRegenerateVariant(v, false) }}
                          disabled={isRegenerating}
                          className="px-2.5 py-1.5 rounded-lg bg-surface border border-border hover:border-primary text-[11px] font-bold text-muted hover:text-text flex items-center gap-1 transition"
                          title="Regenerate this specific variant"
                        >
                          <RotateCcw className="h-3 w-3" />
                          Regen
                        </button>
                        <button
                          type="button"
                          onClick={(e) => { e.stopPropagation(); handleRegenerateVariant(v, true) }}
                          disabled={isRegenerating}
                          className="px-2.5 py-1.5 rounded-lg bg-surface border border-border hover:border-accent text-[11px] font-bold text-accent flex items-center gap-1 transition"
                          title="Generate a new design inspired by this look"
                        >
                          <Sparkles className="h-3 w-3" />
                          More
                        </button>
                      </div>
                    </motion.div>
                  )
                })}
              </div>
            </div>

            {/* ─── SELECTED VARIANT DETAILS & ADJUSTABLE COPY ───────────────── */}
            <div className="bg-surface border border-border rounded-2xl sm:rounded-3xl p-4 sm:p-6 lg:p-8 space-y-5 sm:space-y-6">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-border pb-4">
                <div>
                  <h3 className="text-lg sm:text-xl font-extrabold text-text flex items-center gap-2">
                    <CheckCircle className="h-5 w-5 text-accent shrink-0" />
                    <span>Selected Post Preview &amp; Copy</span>
                  </h3>
                  <p className="text-xs text-muted mt-0.5">
                    This variant is queued for your history and calendar. You can review or tweak the copy before saving.
                  </p>
                </div>

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={handleDownloadSelected}
                    className="w-full sm:w-auto flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl bg-surface-secondary border border-border hover:bg-surface-hover font-bold text-xs text-text transition min-h-[40px]"
                  >
                    <Download className="h-4 w-4" />
                    Download PNG
                  </button>
                </div>
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 lg:gap-8 items-start">
                {/* Left: Graphic display */}
                <div className="space-y-3">
                  {variantSessionData.generation_mode === 'carousel' ? (
                    <div className="rounded-2xl overflow-hidden border-2 border-accent bg-surface-secondary p-3.5 space-y-3">
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-extrabold uppercase tracking-wider text-accent flex items-center gap-1.5">
                          <Layers className="h-3.5 w-3.5" />
                          <span>
                            Carousel Post Preview (Slide {activeCarouselIndex + 1} of {variantSessionData.variants.length})
                          </span>
                        </span>
                        <span className="text-[10px] font-bold text-muted">
                          Swipeable {variantSessionData.variants.length}-Slide Post
                        </span>
                      </div>

                      <div className="relative rounded-xl overflow-hidden aspect-square bg-black/50 border border-border">
                        <img
                          src={resolveMediaUrl(
                            variantSessionData.variants[activeCarouselIndex]?.image_url || selectedVariantImage
                          )}
                          alt={`Carousel Slide ${activeCarouselIndex + 1}`}
                          className="w-full h-full object-contain"
                        />

                        {variantSessionData.variants.length > 1 && (
                          <>
                            <button
                              type="button"
                              onClick={() =>
                                setActiveCarouselIndex(prev =>
                                  prev > 0 ? prev - 1 : variantSessionData.variants.length - 1
                                )
                              }
                              className="absolute left-3 top-1/2 -translate-y-1/2 h-9 w-9 rounded-full bg-black/75 hover:bg-accent text-white hover:text-black border border-white/20 flex items-center justify-center transition shadow-lg"
                              title="Previous Slide"
                            >
                              <ChevronLeft className="h-5 w-5" />
                            </button>
                            <button
                              type="button"
                              onClick={() =>
                                setActiveCarouselIndex(prev =>
                                  prev < variantSessionData.variants.length - 1 ? prev + 1 : 0
                                )
                              }
                              className="absolute right-3 top-1/2 -translate-y-1/2 h-9 w-9 rounded-full bg-black/75 hover:bg-accent text-white hover:text-black border border-white/20 flex items-center justify-center transition shadow-lg"
                              title="Next Slide"
                            >
                              <ChevronRight className="h-5 w-5" />
                            </button>
                          </>
                        )}
                      </div>

                      {/* Slide Instruction Caption Bar & Edit Slide Image Button */}
                      {variantSessionData.variants[activeCarouselIndex] && (
                        <div className="p-2.5 rounded-xl bg-surface border border-border text-xs flex flex-wrap items-center justify-between gap-2">
                          <div className="min-w-0 flex-1">
                            <span className="font-extrabold text-accent">
                              Slide {activeCarouselIndex + 1} Direction:{' '}
                            </span>
                            <span className="text-muted">
                              {variantSessionData.variants[activeCarouselIndex].slide_prompt ||
                                variantSessionData.variants[activeCarouselIndex].style_direction}
                            </span>
                          </div>
                          <button
                            type="button"
                            onClick={() => handleOpenEditImageModal(variantSessionData.variants[activeCarouselIndex])}
                            className="px-3 py-1.5 rounded-lg bg-blue-500/15 hover:bg-blue-500/25 border border-blue-500/30 text-blue-400 font-bold text-xs flex items-center gap-1.5 transition shrink-0"
                          >
                            <Edit3 className="h-3.5 w-3.5" />
                            <span>Edit This Slide Image</span>
                          </button>
                        </div>
                      )}

                      {/* Ordered Slide Thumbnails Strip */}
                      <div className="flex items-center gap-2 overflow-x-auto pb-1">
                        {variantSessionData.variants.map((slideVar, idx) => (
                          <button
                            key={slideVar.id}
                            type="button"
                            onClick={() => {
                              setActiveCarouselIndex(idx)
                              setSelectedVariantImage(slideVar.image_url)
                            }}
                            className={`relative h-14 w-14 rounded-xl overflow-hidden border-2 shrink-0 transition ${
                              activeCarouselIndex === idx
                                ? 'border-accent ring-2 ring-accent/30'
                                : 'border-border opacity-60 hover:opacity-100'
                            }`}
                          >
                            <img
                              src={resolveMediaUrl(slideVar.image_url)}
                              alt={`Slide ${idx + 1}`}
                              className="w-full h-full object-cover"
                            />
                            <span className="absolute bottom-0.5 right-0.5 px-1 rounded bg-black/80 text-[9px] font-black text-accent">
                              {idx + 1}
                            </span>
                          </button>
                        ))}
                      </div>
                    </div>
                  ) : selectedVariantIds.length >= 2 ? (
                    <div className="rounded-2xl overflow-hidden border-2 border-accent bg-surface-secondary p-3 space-y-2">
                      <div className="flex items-center justify-between">
                        <span className="text-[11px] font-extrabold uppercase tracking-wider text-accent">
                          Side-by-Side Single Post Preview (2 Variants)
                        </span>
                        <span className="text-[10px] text-muted">Published together in 1 post</span>
                      </div>
                      <div className="grid grid-cols-2 gap-2.5">
                        {variantSessionData.variants
                          .filter(v => selectedVariantIds.includes(v.id))
                          .map((v, i) => (
                            <div key={v.id} className="relative rounded-xl overflow-hidden aspect-square bg-black/50 border border-border">
                              <img
                                src={resolveMediaUrl(v.image_url)}
                                alt={`Selected Variant ${i + 1}`}
                                className="w-full h-full object-contain"
                                onError={(e) => {
                                  const target = e.currentTarget;
                                  target.src = `data:image/svg+xml;utf8,<svg xmlns="http://www.w3.org/2000/svg" width="400" height="400" viewBox="0 0 400 400"><rect width="100%" height="100%" fill="%23111827"/><rect x="20" y="20" width="360" height="360" rx="16" fill="none" stroke="%23f97316" stroke-width="3"/><text x="50%" y="45%" text-anchor="middle" fill="%23f97316" font-family="sans-serif" font-weight="bold" font-size="22">Variant ${i + 1}</text><text x="50%" y="55%" text-anchor="middle" fill="%239ca3af" font-family="sans-serif" font-size="13">Visual artwork preview</text></svg>`;
                                }}
                              />
                              <span className="absolute top-2 left-2 px-2 py-0.5 rounded bg-black/80 text-accent font-black text-[10px]">
                                #{i + 1}
                              </span>
                            </div>
                          ))}
                      </div>
                    </div>
                  ) : (
                    <div className="relative rounded-2xl overflow-hidden aspect-square border-2 border-accent bg-surface-secondary">
                      {selectedVariantImage ? (
                        <img
                          src={resolveMediaUrl(selectedVariantImage)}
                          alt="Selected Variant"
                          className="w-full h-full object-contain"
                          onError={(e) => {
                            const target = e.currentTarget;
                            target.src = 'data:image/svg+xml;utf8,<svg xmlns="http://www.w3.org/2000/svg" width="400" height="400" viewBox="0 0 400 400"><rect width="100%" height="100%" fill="%23111827"/><rect x="20" y="20" width="360" height="360" rx="16" fill="none" stroke="%23f97316" stroke-width="3"/><text x="50%" y="45%" text-anchor="middle" fill="%23f97316" font-family="sans-serif" font-weight="bold" font-size="22">Variant Preview</text><text x="50%" y="55%" text-anchor="middle" fill="%239ca3af" font-family="sans-serif" font-size="13">Visual artwork preview</text></svg>';
                          }}
                        />
                      ) : (
                        <Skeleton width="100%" height="100%" rounded="2xl" />
                      )}
                    </div>
                  )}
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted">
                    <span>All variants saved permanently to your library</span>
                    <div className="flex items-center gap-2">
                      {variantSessionData.generation_mode !== 'carousel' && (
                        <button
                          type="button"
                          onClick={() => {
                            const activeVar = variantSessionData.variants.find(v => v.id === selectedVariantId) || variantSessionData.variants[0]
                            if (activeVar) handleOpenEditImageModal(activeVar)
                          }}
                          className="px-3 py-1 rounded-lg bg-blue-500/15 hover:bg-blue-500/25 border border-blue-500/30 text-blue-400 font-bold text-xs flex items-center gap-1.5 transition"
                        >
                          <Edit3 className="h-3.5 w-3.5" />
                          <span>Edit Image / Fix Text</span>
                        </button>
                      )}
                      {!isUnlimitedAccount && (
                        variantSessionData.variants.find(v => v.id === selectedVariantId)?.source === 'fallback' ? (
                          <span className="text-amber-400 font-bold bg-amber-400/10 border border-amber-400/30 px-2 py-0.5 rounded-md flex items-center gap-1">
                            <AlertTriangle className="h-3.5 w-3.5" /> 0 Credits Deducted (Fallback)
                          </span>
                        ) : (
                          <span className="text-accent font-bold">1 Credit Deducted</span>
                        )
                      )}
                    </div>
                  </div>
                </div>

                {/* Right: Shared copy & schedule */}
                <div className="space-y-5">
                  {/* Multi-Platform Channel Tabs */}
                  <div className="space-y-2">
                    <div className="flex items-center justify-between">
                      <label className="text-xs font-bold uppercase tracking-wider text-muted">
                        Social Platform Copy
                      </label>
                      <span className="text-[11px] font-bold text-accent bg-accent/10 border border-accent/20 px-2.5 py-0.5 rounded-full">
                        Generated for all 5 channels
                      </span>
                    </div>

                    <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-1.5 sm:gap-2 p-1.5 rounded-2xl bg-surface-secondary border border-border">
                      <button
                        type="button"
                        onClick={() => switchPlatformTab('instagram_post')}
                        className={`flex items-center justify-center gap-1.5 py-2 sm:py-2.5 px-2 sm:px-2.5 rounded-xl text-xs font-black transition-all min-h-[42px] ${activePlatformTab === 'instagram_post'
                            ? 'bg-accent text-black shadow-md shadow-accent/20'
                            : 'text-muted hover:text-text hover:bg-surface/60'
                          }`}
                      >
                        <svg className="h-3.5 w-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                          <rect width="20" height="20" x="2" y="2" rx="5" ry="5" />
                          <path d="M16 11.37A4 4 0 1 1 12.63 8 4 4 0 0 1 16 11.37z" />
                          <line x1="17.5" x2="17.51" y1="6.5" y2="6.5" />
                        </svg>
                        <span>Instagram</span>
                      </button>

                      <button
                        type="button"
                        onClick={() => switchPlatformTab('linkedin_post')}
                        className={`flex items-center justify-center gap-1.5 py-2 sm:py-2.5 px-2 sm:px-2.5 rounded-xl text-xs font-black transition-all min-h-[42px] ${activePlatformTab === 'linkedin_post'
                            ? 'bg-accent text-black shadow-md shadow-accent/20'
                            : 'text-muted hover:text-text hover:bg-surface/60'
                          }`}
                      >
                        <svg className="h-3.5 w-3.5 fill-current" viewBox="0 0 24 24">
                          <path d="M19 0h-14c-2.761 0-5 2.239-5 5v14c0 2.761 2.239 5 5 5h14c2.762 0 5-2.239 5-5v-14c0-2.761-2.238-5-5-5zm-11 19h-3v-11h3v11zm-1.5-12.268c-.966 0-1.75-.779-1.75-1.75s.784-1.75 1.75-1.75 1.75.779 1.75 1.75-.784 1.75-1.75 1.75zm13.5 12.268h-3v-5.604c0-3.368-4-3.113-4 0v5.604h-3v-11h3v1.765c1.396-2.586 7-2.777 7 2.476v6.759z" />
                        </svg>
                        <span>LinkedIn</span>
                      </button>

                      <button
                        type="button"
                        onClick={() => switchPlatformTab('facebook_post')}
                        className={`flex items-center justify-center gap-1.5 py-2 sm:py-2.5 px-2 sm:px-2.5 rounded-xl text-xs font-black transition-all min-h-[42px] ${activePlatformTab === 'facebook_post'
                            ? 'bg-accent text-black shadow-md shadow-accent/20'
                            : 'text-muted hover:text-text hover:bg-surface/60'
                          }`}
                      >
                        <svg className="h-3.5 w-3.5 fill-current" viewBox="0 0 24 24">
                          <path d="M9 8h-3v4h3v12h5v-12h3.642l.358-4h-4v-1.667c0-.955.192-1.333 1.115-1.333h2.885v-5h-3.808c-3.596 0-5.192 1.583-5.192 4.615v3.385z" />
                        </svg>
                        <span>Facebook</span>
                      </button>

                      <button
                        type="button"
                        onClick={() => switchPlatformTab('twitter_post')}
                        className={`flex items-center justify-center gap-1.5 py-2 sm:py-2.5 px-2 sm:px-2.5 rounded-xl text-xs font-black transition-all min-h-[42px] ${activePlatformTab === 'twitter_post'
                            ? 'bg-accent text-black shadow-md shadow-accent/20'
                            : 'text-muted hover:text-text hover:bg-surface/60'
                          }`}
                      >
                        <svg className="h-3.5 w-3.5 fill-current" viewBox="0 0 24 24">
                          <path d="M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z" />
                        </svg>
                        <span>Twitter / X</span>
                      </button>

                      <button
                        type="button"
                        onClick={() => switchPlatformTab('tiktok')}
                        className={`flex items-center justify-center gap-1.5 py-2 sm:py-2.5 px-2 sm:px-2.5 rounded-xl text-xs font-black transition-all min-h-[42px] ${activePlatformTab === 'tiktok'
                            ? 'bg-accent text-black shadow-md shadow-accent/20'
                            : 'text-muted hover:text-text hover:bg-surface/60'
                          }`}
                      >
                        <svg className="h-3.5 w-3.5 fill-current" viewBox="0 0 24 24">
                          <path d="M19.59 6.69a4.83 4.83 0 0 1-3.77-4.25V2h-3.45v13.67a2.89 2.89 0 0 1-5.2 1.74 2.89 2.89 0 0 1 2.31-4.64c.29 0 .58.04.85.12V9.41a6.33 6.33 0 0 0-.85-.06 6.34 6.34 0 0 0-6.34 6.34 6.34 6.34 0 0 0 8.78 5.86 6.34 6.34 0 0 0 3.9-5.86V9.17a8.28 8.28 0 0 0 4.84 1.55v-3.48a4.85 4.85 0 0 1-1.07-.55z" />
                        </svg>
                        <span>TikTok</span>
                      </button>
                    </div>
                  </div>

                  <div className="space-y-2">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <label className="text-xs font-bold uppercase tracking-wider text-muted">
                          {activePlatformTab === 'instagram_post' && 'Instagram Caption'}
                          {activePlatformTab === 'linkedin_post' && 'LinkedIn Professional Post'}
                          {activePlatformTab === 'facebook_post' && 'Facebook Community Post'}
                          {activePlatformTab === 'twitter_post' && 'Twitter / X Tweet'}
                        </label>
                        {variantSessionData.caption_source === 'fallback' && (
                          <span className="text-[10px] bg-amber-500/15 text-amber-400 border border-amber-500/30 px-2 py-0.5 rounded-full font-bold flex items-center gap-1">
                            <AlertTriangle className="h-3 w-3" /> Fallback Copy
                          </span>
                        )}
                      </div>
                      <CopyButton text={captionText} label="Caption" />
                    </div>
                    <textarea
                      value={captionText}
                      onChange={(e) => handleCaptionChange(e.target.value)}
                      rows={5}
                      className="w-full bg-surface-secondary border border-border rounded-2xl p-4 text-sm leading-relaxed text-text focus:border-primary focus:ring-1 focus:ring-primary outline-none transition"
                    />
                  </div>

                  {/* Hashtags */}
                  <div className="space-y-2">
                    <label className="text-xs font-bold uppercase tracking-wider text-muted">Hashtags</label>
                    <div className="flex flex-wrap gap-1.5">
                      {hashtagsList.map((tag, idx) => (
                        <span key={idx} className="px-3 py-1 bg-surface-secondary border border-border text-accent rounded-full text-xs font-bold">
                          {tag}
                        </span>
                      ))}
                    </div>
                  </div>

                  {/* Schedule recommendation */}
                  <div className="p-4 rounded-2xl bg-surface-secondary border border-border flex items-center justify-between">
                    <div>
                      <p className="text-[11px] font-bold text-muted uppercase">
                        Recommended Posting Time ({activePlatformTab.replace('_post', '').toUpperCase()})
                      </p>
                      <p className="text-base font-extrabold text-text mt-0.5">
                        {platformCopies[activePlatformTab]?.best_time || variantSessionData.posting_time_suggestion || 'Today 7:00 PM'}
                      </p>
                    </div>
                    <span className="px-3 py-1 rounded-full bg-accent/15 text-accent border border-accent/30 text-xs font-bold">
                      Optimal Reach
                    </span>
                  </div>

                  <div className="pt-2 space-y-2.5">
                    {requireApproval && (
                      <div className="flex items-center gap-2 p-3 bg-blue-500/10 border border-blue-500/20 rounded-xl text-xs text-blue-300">
                        <ShieldCheck className="h-4 w-4 shrink-0 text-blue-400" />
                        <span>Team approval required: Submitting will alert your approvers before any live publishing.</span>
                      </div>
                    )}
                    <button
                      type="button"
                      disabled={postingNow}
                      onClick={handlePostNow}
                      className="w-full py-3.5 px-4 bg-primary hover:bg-primary/90 text-white font-extrabold rounded-xl text-sm flex items-center justify-center gap-2 transition shadow-lg disabled:opacity-50"
                    >
                      {postingNow ? (
                        <>
                          <Loader2 className="h-4 w-4 animate-spin" />
                          <span>Publishing Live...</span>
                        </>
                      ) : (
                        <>
                          <Zap className="h-4 w-4 text-accent fill-accent" />
                          <span>Post Now</span>
                        </>
                      )}
                    </button>

                    <button
                      type="button"
                      onClick={handleOpenScheduleModal}
                      className="w-full py-3 px-4 bg-surface-secondary hover:bg-surface-hover border border-border text-text font-bold rounded-xl text-xs flex items-center justify-center gap-2 transition"
                    >
                      <span>Schedule</span>
                      <ArrowRight className="h-3.5 w-3.5 text-muted" />
                    </button>

                    <button
                      type="button"
                      disabled={submittingApproval}
                      onClick={handleSubmitForApproval}
                      className="w-full py-3 px-4 bg-accent hover:bg-accent-hover text-black font-extrabold rounded-xl text-xs flex items-center justify-center gap-2 transition shadow-accent-glow disabled:opacity-50"
                    >
                      <ShieldCheck className="h-4 w-4" />
                      <span>{submittingApproval ? 'Sending for Approval...' : 'Send for Approval'}</span>
                    </button>

                    {noApproverWarning && (
                      <motion.div
                        initial={{ opacity: 0, y: 6 }}
                        animate={{ opacity: 1, y: 0 }}
                        className="p-4 rounded-2xl bg-amber-500/15 border border-amber-500/40 text-amber-200 space-y-3"
                      >
                        <div className="flex items-start gap-2.5">
                          <AlertTriangle className="h-4 w-4 text-amber-400 shrink-0 mt-0.5" />
                          <p className="text-xs font-bold leading-relaxed text-amber-100">
                            You haven&apos;t created an Approval Account yet. Please create one before sending content for approval.
                          </p>
                        </div>
                        <div className="flex flex-wrap items-center gap-2">
                          <button
                            type="button"
                            onClick={() => router.push('/approvals?setup_approver=true')}
                            className="px-3.5 py-2 rounded-xl bg-accent hover:bg-accent-hover text-black font-extrabold text-xs flex items-center gap-1.5 transition shadow-sm"
                          >
                            <UserPlus className="h-3.5 w-3.5" />
                            <span>Create Approval Account</span>
                          </button>
                          <button
                            type="button"
                            onClick={() => router.push('/approvals?setup_approver=true')}
                            className="px-3.5 py-2 rounded-xl bg-surface hover:bg-surface-secondary border border-border text-text font-bold text-xs flex items-center gap-1.5 transition"
                          >
                            <span>Go to Approval Setup</span>
                            <ArrowRight className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </motion.div>
                    )}
                  </div>
                </div>
              </div>
            </div>

          </motion.div>
        )}

      </div>

      {/* ─── EDIT GENERATED IMAGE / FIX TEXT MODAL ─────────────────────────── */}
      {editingVariant && (
        <div
          onClick={() => !isApplyingImageEdit && setEditingVariant(null)}
          className="fixed inset-0 bg-black/85 backdrop-blur-sm z-[70] flex items-center justify-center p-3 sm:p-4 overflow-y-auto"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="max-w-2xl w-full max-h-[calc(100dvh-1.5rem)] overflow-y-auto bg-surface border border-border rounded-3xl p-4 sm:p-6 shadow-2xl space-y-4 my-auto"
          >
            <div className="flex items-center justify-between border-b border-border pb-3">
              <div>
                <h3 className="text-base font-extrabold text-text flex items-center gap-2">
                  <Edit3 className="h-4 w-4 text-blue-400" />
                  <span>Edit Generated Image &amp; Text ({editingVariant.variant_label})</span>
                </h3>
                <p className="text-[11px] text-muted">
                  Fix wrong website URLs, remove fake phone numbers or slide numbers, or customize text fields directly on the image.
                </p>
              </div>
              <button
                type="button"
                disabled={isApplyingImageEdit}
                onClick={() => setEditingVariant(null)}
                className="p-1.5 rounded-lg bg-surface-secondary border border-border text-muted hover:text-text"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {/* Edit Mode Switcher */}
            <div className="grid grid-cols-2 gap-2 p-1 rounded-2xl bg-surface-secondary border border-border">
              <button
                type="button"
                onClick={() => setEditImgMode('ai_edit')}
                className={`py-2 px-3 rounded-xl text-xs font-extrabold transition ${
                  editImgMode === 'ai_edit'
                    ? 'bg-accent text-black shadow-sm'
                    : 'text-muted hover:text-text'
                }`}
              >
                ✨ AI Edit Current Image (Keep Design)
              </button>
              <button
                type="button"
                onClick={() => setEditImgMode('template_overlay')}
                className={`py-2 px-3 rounded-xl text-xs font-extrabold transition ${
                  editImgMode === 'template_overlay'
                    ? 'bg-accent text-black shadow-sm'
                    : 'text-muted hover:text-text'
                }`}
              >
                🔤 Editable Text Overlay Template
              </button>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-5 gap-4 items-start">
              {/* Thumbnail of current image */}
              <div className="sm:col-span-2 space-y-2">
                <div className="relative rounded-2xl overflow-hidden aspect-square bg-black border border-border">
                  <img
                    src={resolveMediaUrl(editingVariant.image_url)}
                    alt="Current Image"
                    className="w-full h-full object-contain"
                  />
                </div>
                <p className="text-[10px] text-muted text-center">
                  0 extra credits charged for editing an existing image
                </p>
              </div>

              {/* Editable Controls */}
              <div className="sm:col-span-3 space-y-3">
                {/* Quick Fix Chips */}
                <div className="space-y-1">
                  <label className="text-[10px] font-bold uppercase tracking-wider text-muted block">
                    1-Click Quick Fixes
                  </label>
                  <div className="flex flex-wrap gap-1.5">
                    <button
                      type="button"
                      onClick={() => {
                        const web = editImgWebsite || brandWebsiteDefault || 'tntinnov.com'
                        const em = editImgEmail || brandEmailDefault || 'info@tntinnov.com'
                        setEditImgInstruction(prev =>
                          `${prev ? prev + ' ' : ''}Replace the website URL with '${web}' and email with '${em}'.`.trim()
                        )
                      }}
                      className="px-2.5 py-1 rounded-lg bg-surface-secondary hover:bg-surface-hover border border-border text-[11px] font-bold text-accent transition"
                    >
                      🌐 Fix Website &amp; Email
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setEditImgPhone('')
                        setEditImgInstruction(prev =>
                          `${prev ? prev + ' ' : ''}Completely remove the phone number badge (e.g. +92 300 1234567) from the image.`.trim()
                        )
                      }}
                      className="px-2.5 py-1 rounded-lg bg-surface-secondary hover:bg-surface-hover border border-border text-[11px] font-bold text-amber-300 transition"
                    >
                      📵 Remove Phone Number
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setEditImgInstruction(prev =>
                          `${prev ? prev + ' ' : ''}Remove 'Slide 04', 'Slide 4', 'Slide 3', or any slide number text from the corners/bottom of the image.`.trim()
                        )
                      }}
                      className="px-2.5 py-1 rounded-lg bg-surface-secondary hover:bg-surface-hover border border-border text-[11px] font-bold text-blue-300 transition"
                    >
                      🔢 Remove &quot;Slide&quot; Number
                    </button>
                  </div>
                </div>

                {/* Verified Contact & Text Fields */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  <div className="space-y-1">
                    <label className="text-[10px] font-bold uppercase tracking-wider text-muted block">
                      Headline Text on Image
                    </label>
                    <input
                      type="text"
                      value={editImgHeadline}
                      onChange={(e) => setEditImgHeadline(e.target.value)}
                      placeholder="e.g. Let's Talk About Your Project"
                      className="w-full px-3 py-2 rounded-xl bg-surface-secondary border border-border text-xs text-text focus:outline-none focus:border-accent"
                    />
                  </div>
                  <div className="space-y-1">
                    <label className="text-[10px] font-bold uppercase tracking-wider text-muted block">
                      Website URL (Verified)
                    </label>
                    <input
                      type="text"
                      value={editImgWebsite}
                      onChange={(e) => setEditImgWebsite(e.target.value)}
                      placeholder="e.g. www.tntinnov.com"
                      className="w-full px-3 py-2 rounded-xl bg-surface-secondary border border-border text-xs text-text focus:outline-none focus:border-accent"
                    />
                  </div>
                  <div className="space-y-1">
                    <label className="text-[10px] font-bold uppercase tracking-wider text-muted block">
                      Contact Email
                    </label>
                    <input
                      type="text"
                      value={editImgEmail}
                      onChange={(e) => setEditImgEmail(e.target.value)}
                      placeholder="e.g. info@tntinnov.com"
                      className="w-full px-3 py-2 rounded-xl bg-surface-secondary border border-border text-xs text-text focus:outline-none focus:border-accent"
                    />
                  </div>
                  <div className="space-y-1">
                    <label className="text-[10px] font-bold uppercase tracking-wider text-muted block">
                      Phone Number (Blank = Remove)
                    </label>
                    <input
                      type="text"
                      value={editImgPhone}
                      onChange={(e) => setEditImgPhone(e.target.value)}
                      placeholder="Leave empty to remove phone badge"
                      className="w-full px-3 py-2 rounded-xl bg-surface-secondary border border-border text-xs text-text focus:outline-none focus:border-accent"
                    />
                  </div>
                </div>

                {editImgMode === 'template_overlay' ? (
                  <div className="space-y-2">
                    <div className="space-y-1">
                      <label className="text-[10px] font-bold uppercase tracking-wider text-muted block">
                        Subheadline / Supporting Text
                      </label>
                      <input
                        type="text"
                        value={editImgSubtext}
                        onChange={(e) => setEditImgSubtext(e.target.value)}
                        placeholder="e.g. Working with clients in Pakistan and worldwide"
                        className="w-full px-3 py-2 rounded-xl bg-surface-secondary border border-border text-xs text-text focus:outline-none focus:border-accent"
                      />
                    </div>
                    <div className="space-y-1">
                      <label className="text-[10px] font-bold uppercase tracking-wider text-muted block">
                        CTA Button Badge
                      </label>
                      <input
                        type="text"
                        value={editImgCta}
                        onChange={(e) => setEditImgCta(e.target.value)}
                        placeholder="e.g. Visit tntinnov.com"
                        className="w-full px-3 py-2 rounded-xl bg-surface-secondary border border-border text-xs text-text focus:outline-none focus:border-accent"
                      />
                    </div>
                  </div>
                ) : (
                  <div className="space-y-1">
                    <label className="text-[10px] font-bold uppercase tracking-wider text-muted block">
                      Specific Edit Instructions for AI
                    </label>
                    <textarea
                      rows={3}
                      value={editImgInstruction}
                      onChange={(e) => setEditImgInstruction(e.target.value)}
                      placeholder="e.g. Change www.tntinnovations.com to tntinnov.com, remove the phone number +92 300 1234567, and remove 'Slide 04' from the bottom right."
                      className="w-full p-3 rounded-xl bg-surface-secondary border border-border text-xs text-text focus:outline-none focus:border-accent"
                    />
                  </div>
                )}
              </div>
            </div>

            <div className="flex items-center justify-end gap-2 pt-3 border-t border-border">
              <button
                type="button"
                disabled={isApplyingImageEdit}
                onClick={() => setEditingVariant(null)}
                className="px-4 py-2 rounded-xl bg-surface-secondary text-muted hover:text-text text-xs font-bold"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={isApplyingImageEdit}
                onClick={handleApplyImageEdit}
                className="px-5 py-2.5 rounded-xl bg-accent hover:bg-accent-hover text-black font-extrabold text-xs flex items-center gap-1.5 disabled:opacity-50 shadow-accent-glow"
              >
                {isApplyingImageEdit ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Check className="h-3.5 w-3.5" />}
                <span>{isApplyingImageEdit ? 'Updating Image...' : 'Apply Image Edits'}</span>
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ─── DIRECT SCHEDULE MODAL (REUSES GENERATED CONTENT) ────────────── */}
      {showScheduleModal && (
        <div
          onClick={() => setShowScheduleModal(false)}
          className="fixed inset-0 bg-black/80 backdrop-blur-sm z-[60] flex items-center justify-center p-3 sm:p-4 overflow-y-auto"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="max-w-md w-full max-h-[calc(100dvh-1.5rem)] overflow-y-auto bg-surface border border-border rounded-3xl p-4 sm:p-6 shadow-2xl space-y-5 my-auto"
          >
            <div className="flex items-center justify-between border-b border-border pb-3">
              <div>
                <h3 className="text-base font-extrabold text-text">Schedule Generated Post</h3>
                <p className="text-[11px] text-muted">Automatically reuses your generated image, captions, and hashtags.</p>
              </div>
              <button
                type="button"
                onClick={() => setShowScheduleModal(false)}
                className="p-1.5 rounded-lg bg-surface-secondary border border-border text-muted hover:text-text"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <label className="text-xs font-bold text-muted uppercase">Target Platforms</label>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setSelectedPlatforms(['instagram', 'facebook', 'linkedin', 'twitter', 'tiktok'])}
                    className="text-[11px] font-bold text-accent hover:underline"
                  >
                    Select All
                  </button>
                  <span className="text-muted text-[10px]">|</span>
                  <button
                    type="button"
                    onClick={() => setSelectedPlatforms([])}
                    className="text-[11px] font-bold text-muted hover:text-text hover:underline"
                  >
                    Deselect All
                  </button>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-2">
                {[
                  { id: 'instagram', label: 'Instagram' },
                  { id: 'facebook', label: 'Facebook' },
                  { id: 'linkedin', label: 'LinkedIn' },
                  { id: 'twitter', label: 'Twitter / X' },
                  { id: 'tiktok', label: 'TikTok' },
                ].map(p => {
                  const checked = selectedPlatforms.includes(p.id)
                  return (
                    <label
                      key={p.id}
                      className={`flex items-center gap-2 p-2.5 rounded-xl border text-xs font-bold cursor-pointer transition ${
                        checked
                          ? 'bg-primary/15 border-primary text-text'
                          : 'bg-surface-secondary border-border text-muted'
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => togglePlatform(p.id)}
                        className="rounded border-border text-primary focus:ring-primary"
                      />
                      <span>{p.label}</span>
                    </label>
                  )
                })}
              </div>
            </div>

            <div className="space-y-1.5">
              <label className="text-xs font-bold text-muted uppercase block">Publish Date &amp; Time</label>
              <input
                type="datetime-local"
                value={scheduleDateTime}
                onChange={(e) => setScheduleDateTime(e.target.value)}
                className="w-full bg-surface-secondary border border-border rounded-xl px-3.5 py-2.5 text-xs text-text focus:outline-none focus:border-primary"
              />
            </div>

            <div className="flex items-center justify-end gap-2 pt-2 border-t border-border">
              <button
                type="button"
                onClick={() => setShowScheduleModal(false)}
                className="px-4 py-2 rounded-xl bg-surface-secondary text-muted hover:text-text text-xs font-bold"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={scheduling}
                onClick={handleConfirmSchedule}
                className="px-5 py-2 rounded-xl bg-accent hover:bg-accent-hover text-black font-extrabold text-xs flex items-center gap-1.5 disabled:opacity-50"
              >
                {scheduling ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Check className="h-3.5 w-3.5" />}
                <span>{scheduling ? 'Scheduling...' : 'Confirm Schedule'}</span>
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ─── FULL-SIZE MODAL PREVIEW ───────────────────────────────────────── */}
      <AnimatePresence>
        {previewImageUrl && (
          <div
            onClick={() => setPreviewImageUrl(null)}
            className="fixed inset-0 bg-black/85 backdrop-blur-md z-[60] flex items-center justify-center p-3 sm:p-4 cursor-pointer overflow-y-auto"
          >
            <motion.div
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.95 }}
              onClick={(e) => e.stopPropagation()}
              className="relative max-w-2xl w-full bg-surface border border-border rounded-3xl p-4 overflow-hidden shadow-2xl"
            >
              <div className="flex items-center justify-between pb-3 border-b border-border mb-3">
                <span className="text-sm font-extrabold text-text">Full-Size High-Resolution Preview</span>
                <button
                  type="button"
                  onClick={() => setPreviewImageUrl(null)}
                  className="p-1 rounded-lg bg-surface-secondary border border-border hover:bg-surface-hover text-muted hover:text-text transition"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>

              <div className="relative rounded-2xl overflow-hidden aspect-square bg-black">
                <img src={resolveMediaUrl(previewImageUrl)} alt="Full Size Preview" className="w-full h-full object-contain" />
              </div>

              <div className="flex items-center justify-end gap-3 mt-4 pt-3 border-t border-border">
                <a
                  href={resolveMediaUrl(previewImageUrl)}
                  target="_blank"
                  rel="noreferrer"
                  className="px-4 py-2 rounded-xl bg-surface-secondary border border-border text-text font-bold text-xs flex items-center gap-1.5 hover:bg-surface-hover transition"
                >
                  Open in New Tab <ExternalLink className="h-3.5 w-3.5" />
                </a>
                <button
                  type="button"
                  onClick={() => setPreviewImageUrl(null)}
                  className="px-4 py-2 rounded-xl bg-accent text-black font-extrabold text-xs hover:bg-accent-hover transition shadow-accent-glow"
                >
                  Done
                </button>
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>
    </div>
  )
}
