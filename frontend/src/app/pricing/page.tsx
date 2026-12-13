'use client'

import React, { useState, useEffect } from 'react'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import {
  Check,
  X,
  Zap,
  Sparkles,
  ArrowRight,
  Building2,
  Flame,
  Image as ImageIcon,
  RefreshCw,
  Mail,
  ShieldCheck
} from 'lucide-react'
import api, { submitEnterpriseInquiry } from '@/lib/api'
import toast, { Toaster } from 'react-hot-toast'

const PLATFORM_LABELS: Record<string, string> = {
  facebook: 'Facebook',
  instagram: 'Instagram',
  linkedin: 'LinkedIn',
  twitter: 'X (Twitter)',
  tiktok: 'TikTok'
}

const ALL_PLATFORM_KEYS = ['facebook', 'instagram', 'linkedin', 'twitter', 'tiktok']

const FALLBACK_FOUR_TIER_PLANS = [
  {
    id: 'basic',
    name: 'Basic Plan',
    description: 'Essential AI visuals & publishing for Facebook, Instagram, and LinkedIn.',
    price_usd: 20,
    price_annual_usd: 192,
    is_custom_pricing: false,
    credits: 300,
    brands: 1,
    allowed_platforms: ['facebook', 'instagram', 'linkedin'],
    supported_resolutions: ['1K', '2K', '4K'],
    features: [
      '300 Monthly Credits (1 credit = 1K image)',
      '1K (1 credit), 2K (2 credits) & 4K (4 credits) generation',
      'Facebook, Instagram & LinkedIn publishing',
      '1 Active Registered Company (replaceable anytime)',
      'Monthly credit reset on billing cycle'
    ]
  },
  {
    id: 'pro',
    name: 'Pro Plan',
    description: 'Full 5-platform publishing including X (Twitter) & TikTok with 700 monthly credits.',
    price_usd: 40,
    price_annual_usd: 384,
    is_custom_pricing: false,
    credits: 700,
    brands: 1,
    allowed_platforms: ['facebook', 'instagram', 'linkedin', 'twitter', 'tiktok'],
    supported_resolutions: ['1K', '2K', '4K'],
    features: [
      '700 Monthly Credits (1 credit = 1K image)',
      '1K (1 credit), 2K (2 credits) & 4K (4 credits) generation',
      'All 5 Platforms: Facebook, Instagram, LinkedIn, X & TikTok',
      '1 Active Registered Company (replaceable anytime)',
      'Autopilot Weekly Planner & Analytics'
    ]
  },
  {
    id: 'premium',
    name: 'Premium Plan',
    description: 'High-volume 1,500 monthly credits across all social channels & 4K studio.',
    price_usd: 90,
    price_annual_usd: 864,
    is_custom_pricing: false,
    credits: 1500,
    brands: 1,
    allowed_platforms: ['facebook', 'instagram', 'linkedin', 'twitter', 'tiktok'],
    supported_resolutions: ['1K', '2K', '4K'],
    features: [
      '1,500 Monthly Credits (1 credit = 1K image)',
      '1K (1 credit), 2K (2 credits) & 4K (4 credits) generation',
      'All Supported Social Media Platforms Included',
      '1 Active Registered Company (replaceable anytime)',
      'Priority Rendering Queue & Team Approval Workflow'
    ]
  },
  {
    id: 'enterprise',
    name: 'Enterprise Plan',
    description: 'Custom credit volume, multi-company limits, and tailored SLAs for organizations.',
    price_usd: 0,
    price_annual_usd: 0,
    price_local: 'Negotiable',
    is_custom_pricing: true,
    contact_url: 'mailto:info@tntinnov.com?subject=BrandFlux%20Enterprise%20Plan%20Inquiry',
    credits: 5000,
    brands: 5,
    allowed_platforms: ['facebook', 'instagram', 'linkedin', 'twitter', 'tiktok'],
    supported_resolutions: ['1K', '2K', '4K'],
    features: [
      'Custom Monthly Credits tailored to your volume',
      '1K, 2K & 4K Ultra-HD Image Generation',
      'Configurable Social Media Platforms & Limits',
      'Configurable Multi-Company / Agency Workspaces',
      'Dedicated Onboarding & Priority Support'
    ]
  }
]

export default function PricingPage() {
  const router = useRouter()
  const [billingCycle, setBillingCycle] = useState<'monthly' | 'annual'>('monthly')
  const [plans, setPlans] = useState<any[]>([])
  const [loading, setLoading] = useState(true)
  const [userStatus, setUserStatus] = useState<any>(null)

  // Enterprise Contact Modal State
  const [enterpriseModalOpen, setEnterpriseModalOpen] = useState(false)
  const [entForm, setEntForm] = useState({
    contact_name: '',
    contact_email: '',
    company_name: '',
    expected_monthly_credits: '3000',
    companies_needed: '3',
    platforms_needed: ['facebook', 'instagram', 'linkedin', 'twitter', 'tiktok'],
    notes: ''
  })
  const [submittingEnterprise, setSubmittingEnterprise] = useState(false)

  useEffect(() => {
    loadPricingData()
    if (typeof window !== 'undefined') {
      const sp = new URLSearchParams(window.location.search)
      if (sp.get('contact') === 'enterprise') {
        setEnterpriseModalOpen(true)
      }
    }
  }, [])

  const loadPricingData = async () => {
    try {
      setLoading(true)
      const res = await api.get('/billing/plans')
      const allPlans = Array.isArray(res.data) ? res.data : []
      const activePlans = allPlans.filter((p: any) => p.id !== 'trial' && p.id !== 'free')
      if (activePlans.length > 0) {
        setPlans(activePlans)
      } else {
        setPlans(FALLBACK_FOUR_TIER_PLANS)
      }

      try {
        const statusRes = await api.get('/billing/status')
        setUserStatus(statusRes.data)
        if (statusRes.data?.email) {
          setEntForm(prev => ({ ...prev, contact_email: prev.contact_email || statusRes.data.email }))
        }
      } catch {
        setUserStatus(null)
      }
    } catch (err) {
      console.error('Failed to load pricing:', err)
      setPlans(FALLBACK_FOUR_TIER_PLANS)
    } finally {
      setLoading(false)
    }
  }

  const handleSelectPlan = (plan: any) => {
    if (plan.is_custom_pricing || plan.id === 'enterprise') {
      setEnterpriseModalOpen(true)
      return
    }

    if (!userStatus) {
      router.push('/signup')
      return
    }

    router.push(`/payment?plan=${plan.id}&cycle=${billingCycle}`)
  }

  const handleEnterpriseSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!entForm.contact_name.trim() || !entForm.contact_email.trim()) {
      toast.error('Please enter your name and email address.')
      return
    }
    try {
      setSubmittingEnterprise(true)
      const res = await submitEnterpriseInquiry({
        contact_name: entForm.contact_name.trim(),
        contact_email: entForm.contact_email.trim(),
        company_name: entForm.company_name.trim() || undefined,
        expected_monthly_credits: parseInt(entForm.expected_monthly_credits, 10) || undefined,
        companies_needed: parseInt(entForm.companies_needed, 10) || 1,
        platforms_needed: entForm.platforms_needed,
        notes: entForm.notes.trim() || undefined
      })
      toast.success(res?.message || 'Inquiry submitted! Our team will contact you shortly.')
      setEnterpriseModalOpen(false)
    } catch (err: any) {
      toast.error(err.response?.data?.detail || 'Failed to submit inquiry. Please try again.')
    } finally {
      setSubmittingEnterprise(false)
    }
  }

  const handleBuyCreditPack = async () => {
    if (!userStatus) {
      router.push('/signup')
      return
    }
    if (userStatus.is_trial) {
      toast.error('Credit packs are available on active Basic, Pro, Premium, or Enterprise plans.')
      return
    }
    try {
      const res = await api.post('/billing/credit-pack', { amount: 20, pack_name: 'Standard 20 Pack' })
      toast.success(res.data.message || 'Credit pack request submitted!')
      loadPricingData()
    } catch (err: any) {
      const msg = err.response?.data?.detail?.message || err.response?.data?.detail || 'Failed to request pack.'
      toast.error(typeof msg === 'string' ? msg : JSON.stringify(msg))
    }
  }

  const enterprisePlanObj = plans.find(p => p.id === 'enterprise' || p.is_custom_pricing)

  return (
    <div className="min-h-screen bg-[#05060A] text-[#F4F5F7] selection:bg-[#D4FF24] selection:text-black">
      <Toaster position="top-right" />

      {/* Navigation Header */}
      <nav className="border-b border-[#0D0F16] bg-[#05060A]/90 backdrop-blur-md sticky top-0 z-40">
        <div className="max-w-7xl mx-auto px-6 h-16 flex items-center justify-between">
          <Link href="/" className="flex items-center gap-2.5">
            <div className="h-8 w-8 rounded-xl bg-[#1558C9] flex items-center justify-center shadow-lg shadow-[#1558C9]/20">
              <span className="text-white font-black text-sm tracking-tighter">BF</span>
            </div>
            <span className="font-extrabold text-base tracking-tight text-white">Brandflux</span>
          </Link>

          <div className="flex items-center gap-4">
            {userStatus ? (
              <Link
                href="/dashboard"
                className="px-4 py-2 rounded-xl bg-[#1558C9] hover:bg-[#4C8DFF] text-white font-bold text-xs transition"
              >
                Go to Dashboard &rarr;
              </Link>
            ) : (
              <>
                <Link
                  href="/login"
                  className="px-4 py-2 text-xs font-bold text-[#A0A5B5] hover:text-white transition"
                >
                  Log In
                </Link>
                <Link
                  href="/signup"
                  className="px-4 py-2 rounded-xl bg-[#D4FF24] hover:bg-[#bfe61f] text-black font-extrabold text-xs transition shadow-md shadow-[#D4FF24]/10"
                >
                  Get Started
                </Link>
              </>
            )}
          </div>
        </div>
      </nav>

      {/* Hero Section */}
      <section className="pt-14 pb-10 px-6 text-center max-w-5xl mx-auto">
        <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-[#1558C9]/15 border border-[#1558C9]/30 text-[#4C8DFF] text-xs font-extrabold uppercase tracking-wider mb-4">
          <Sparkles className="h-3.5 w-3.5" />
          Resolution-Based Monthly Credit System
        </div>
        <h1 className="text-4xl sm:text-5xl font-black tracking-tight text-white leading-tight">
          Transparent Plans Built for <span className="text-[#D4FF24]">Every Brand</span>
        </h1>
        <p className="mt-4 text-base sm:text-lg text-[#A0A5B5] max-w-2xl mx-auto leading-relaxed">
          Generate studio-grade visuals in <strong className="text-white">1K, 2K, or 4K</strong> resolution. 1 credit equals 1K resolution, with fresh monthly allocations every billing cycle.
        </p>

        {/* Resolution Credit Breakdown Strip */}
        <div className="mt-7 grid grid-cols-1 sm:grid-cols-3 gap-3 max-w-2xl mx-auto text-left">
          {[
            { res: '1K Resolution', cost: '1 Credit', desc: 'Crisp standard social feed visual' },
            { res: '2K Resolution', cost: '2 Credits', desc: 'High-definition QHD studio output' },
            { res: '4K Resolution', cost: '4 Credits', desc: 'Ultra-HD flagship campaign quality' },
          ].map((item) => (
            <div key={item.res} className="p-3.5 rounded-2xl bg-[#0D0F16] border border-white/10 flex items-center justify-between gap-2">
              <div>
                <p className="text-xs font-extrabold text-white flex items-center gap-1.5">
                  <ImageIcon className="h-3.5 w-3.5 text-[#4C8DFF]" />
                  {item.res}
                </p>
                <p className="text-[11px] text-[#A0A5B5] mt-0.5">{item.desc}</p>
              </div>
              <span className="px-2.5 py-1 rounded-lg bg-[#D4FF24]/15 border border-[#D4FF24]/30 text-[#D4FF24] text-xs font-black shrink-0">
                {item.cost}
              </span>
            </div>
          ))}
        </div>

        {userStatus?.plan_id === 'non_payment' && (
          <div className="mt-6 max-w-xl mx-auto p-4 rounded-2xl bg-purple-500/15 border border-purple-500/30 text-purple-200 text-xs text-center space-y-1">
            <p className="font-extrabold text-sm text-purple-100 flex items-center justify-center gap-1.5">
              <span>✨ Admin-Declared Non-Payment Account</span>
            </p>
            <p className="text-purple-300/90">
              Your account has unrestricted VIP access across all resolutions and social platforms.
            </p>
          </div>
        )}

        {/* Billing Cycle Toggle */}
        <div className="mt-8 inline-flex items-center gap-3 p-1.5 rounded-2xl bg-[#0D0F16] border border-white/10">
          <button
            type="button"
            onClick={() => setBillingCycle('monthly')}
            className={`px-5 py-2 rounded-xl text-xs font-black transition ${billingCycle === 'monthly'
                ? 'bg-[#1558C9] text-white shadow-md'
                : 'text-[#A0A5B5] hover:text-white'
              }`}
          >
            Monthly Billing
          </button>
          <button
            type="button"
            onClick={() => setBillingCycle('annual')}
            className={`px-5 py-2 rounded-xl text-xs font-black transition flex items-center gap-2 ${billingCycle === 'annual'
                ? 'bg-[#1558C9] text-white shadow-md'
                : 'text-[#A0A5B5] hover:text-white'
              }`}
          >
            <span>Annual Billing</span>
            <span className="px-2 py-0.5 rounded-full bg-[#D4FF24] text-black text-[10px] font-black uppercase">
              Save 20%
            </span>
          </button>
        </div>
      </section>

      {/* Four-Tier Pricing Cards Grid */}
      <section className="max-w-7xl mx-auto px-6 pb-16">
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 items-stretch">
          {plans.map((p) => {
            const isPopular = p.id === 'pro'
            const isCustom = Boolean(p.is_custom_pricing || p.id === 'enterprise')
            const isCurrent = userStatus?.plan_id === p.id
            const allowedPlats: string[] = Array.isArray(p.allowed_platforms)
              ? p.allowed_platforms
              : (p.x_allowed ? ALL_PLATFORM_KEYS : ['facebook', 'instagram', 'linkedin'])
            const supportedRes: string[] = Array.isArray(p.supported_resolutions)
              ? p.supported_resolutions
              : ['1K', '2K', '4K']

            const displayPrice = billingCycle === 'annual'
              ? (p.price_annual_usd ? Math.round(p.price_annual_usd / 12) : Math.round((p.price_usd || 0) * 0.8))
              : p.price_usd

            return (
              <div
                key={p.id}
                className={`relative rounded-3xl p-6 flex flex-col justify-between transition-all duration-300 border ${isPopular
                    ? 'bg-[#0D0F16] border-[#D4FF24] shadow-2xl shadow-[#D4FF24]/10 ring-1 ring-[#D4FF24]/30'
                    : isCustom
                      ? 'bg-gradient-to-b from-[#0D0F16] to-[#1558C9]/15 border-[#4C8DFF]/40 hover:border-[#4C8DFF]'
                      : 'bg-[#0D0F16]/70 border-white/10 hover:border-white/20'
                  }`}
              >
                {isPopular && (
                  <div className="absolute -top-3.5 left-1/2 -translate-x-1/2 px-3 py-1 rounded-full bg-[#D4FF24] text-black text-[10px] font-black uppercase tracking-wider flex items-center gap-1 shadow-md whitespace-nowrap">
                    <Flame className="h-3 w-3 fill-current" />
                    Most Popular
                  </div>
                )}

                <div>
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="text-lg font-extrabold text-white tracking-tight">{p.name}</h3>
                    {isCurrent && (
                      <span className="px-2 py-0.5 rounded-full bg-[#1558C9]/20 text-[#4C8DFF] border border-[#1558C9]/40 text-[9px] font-black uppercase">
                        Active
                      </span>
                    )}
                  </div>

                  {p.description && (
                    <p className="mt-1.5 text-xs text-[#A0A5B5] leading-relaxed min-h-[34px]">
                      {p.description}
                    </p>
                  )}

                  {/* Price */}
                  <div className="mt-4">
                    {isCustom ? (
                      <div>
                        <span className="text-3xl font-black text-white">
                          {p.price_local || 'Negotiable'}
                        </span>
                        <span className="block text-[11px] text-[#4C8DFF] font-bold mt-0.5">
                          Custom pricing &amp; tailored agreement
                        </span>
                      </div>
                    ) : (
                      <div className="flex items-baseline gap-1.5">
                        <span className="text-4xl font-black text-white">${displayPrice}</span>
                        <span className="text-xs text-[#A0A5B5] font-bold">
                          {billingCycle === 'annual' ? '/mo (billed yearly)' : '/month'}
                        </span>
                      </div>
                    )}
                  </div>

                  {/* Monthly Credit Allocation Pill */}
                  <div className="mt-4 p-3 rounded-2xl bg-white/[0.04] border border-white/10 space-y-1.5">
                    <div className="flex items-center justify-between text-xs">
                      <span className="text-[#A0A5B5] font-semibold flex items-center gap-1">
                        <Zap className="h-3.5 w-3.5 text-[#D4FF24]" />
                        Monthly Credits
                      </span>
                      <span className="font-black text-[#D4FF24]">
                        {isCustom ? 'Custom' : `${Number(p.credits || 0).toLocaleString()} / mo`}
                      </span>
                    </div>
                    <div className="flex items-center justify-between text-[11px]">
                      <span className="text-[#A0A5B5]">Resolutions</span>
                      <span className="font-bold text-white">{supportedRes.join(' • ')}</span>
                    </div>
                    <div className="flex items-center justify-between text-[11px]">
                      <span className="text-[#A0A5B5]">Active Companies</span>
                      <span className="font-bold text-white">
                        {isCustom ? `Configurable (${p.brands || 5}+)` : `${p.brands || 1} Active (Replaceable)`}
                      </span>
                    </div>
                  </div>

                  {/* Supported Social Platforms */}
                  <div className="mt-4 space-y-2">
                    <div className="text-[10px] font-black uppercase tracking-wider text-[#A0A5B5]">
                      Social Media Platforms
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {ALL_PLATFORM_KEYS.map((platKey) => {
                        const included = allowedPlats.includes(platKey)
                        return (
                          <span
                            key={platKey}
                            className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-lg text-[10px] font-bold border ${included
                                ? 'bg-emerald-500/15 border-emerald-500/30 text-emerald-300'
                                : 'bg-white/[0.02] border-white/10 text-zinc-500 line-through'
                              }`}
                          >
                            {included ? <Check className="h-2.5 w-2.5" /> : <X className="h-2.5 w-2.5" />}
                            {PLATFORM_LABELS[platKey]}
                          </span>
                        )
                      })}
                    </div>
                  </div>

                  <div className="my-5 border-t border-white/10" />

                  {/* Feature list */}
                  <div className="space-y-2.5">
                    <div className="text-[10px] font-black uppercase tracking-wider text-[#A0A5B5]">Plan Highlights</div>
                    <ul className="space-y-2 text-xs">
                      {(p.features || []).map((feat: string, idx: number) => (
                        <li key={idx} className="flex items-start gap-2 text-[#F4F5F7]">
                          <Check className="h-3.5 w-3.5 text-[#D4FF24] shrink-0 mt-0.5" />
                          <span className="leading-snug">{feat}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>

                <div className="mt-7 pt-3">
                  {isCustom ? (
                    <button
                      type="button"
                      onClick={() => setEnterpriseModalOpen(true)}
                      className="w-full py-3 px-4 rounded-xl font-extrabold text-xs transition flex items-center justify-center gap-1.5 bg-white hover:bg-zinc-200 text-black shadow-lg"
                    >
                      <Mail className="h-3.5 w-3.5" />
                      <span>Contact for Pricing</span>
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={() => handleSelectPlan(p)}
                      className={`w-full py-3 px-4 rounded-xl font-extrabold text-xs transition flex items-center justify-center gap-1.5 ${isCurrent
                          ? 'bg-white/10 text-white cursor-default'
                          : isPopular
                            ? 'bg-[#D4FF24] hover:bg-[#bfe61f] text-black shadow-lg shadow-[#D4FF24]/20'
                            : 'bg-[#1558C9] hover:bg-[#4C8DFF] text-white shadow-md'
                        }`}
                    >
                      <span>{isCurrent ? 'Current Active Plan' : `Subscribe to ${p.name.replace(/ Plan$/i, '')}`}</span>
                      {!isCurrent && <ArrowRight className="h-3.5 w-3.5" />}
                    </button>
                  )}
                </div>
              </div>
            )
          })}
        </div>

        {/* Subscription & Company Policy Info Cards */}
        <div className="mt-8 grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="p-5 rounded-2xl bg-[#0D0F16]/80 border border-white/10 flex items-start gap-3.5">
            <div className="h-9 w-9 rounded-xl bg-[#1558C9]/20 border border-[#1558C9]/40 flex items-center justify-center text-[#4C8DFF] shrink-0">
              <Building2 className="h-4 w-4" />
            </div>
            <div className="space-y-1 text-xs">
              <h4 className="font-extrabold text-white">Flexible Company Replacement Policy</h4>
              <p className="text-[#A0A5B5] leading-relaxed">
                Basic, Pro, and Premium subscriptions support <strong>1 active registered company at a time</strong>. You can edit, remove, or replace your registered company anytime — your remaining monthly credits belong to your subscription account and remain unchanged.
              </p>
            </div>
          </div>

          <div className="p-5 rounded-2xl bg-[#0D0F16]/80 border border-white/10 flex items-start gap-3.5">
            <div className="h-9 w-9 rounded-xl bg-[#D4FF24]/15 border border-[#D4FF24]/30 flex items-center justify-center text-[#D4FF24] shrink-0">
              <RefreshCw className="h-4 w-4" />
            </div>
            <div className="space-y-1 text-xs">
              <h4 className="font-extrabold text-white">Monthly Billing-Cycle Credit Reset</h4>
              <p className="text-[#A0A5B5] leading-relaxed">
                At the start of each new subscription month, your available balance resets automatically to your full monthly plan allocation. Unused credits from the previous billing month expire and do not carry forward.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* Feature Comparison Table (Dynamic from Live Plans) */}
      <section className="max-w-7xl mx-auto px-6 pb-20">
        <div className="text-center mb-10">
          <h2 className="text-2xl sm:text-3xl font-black text-white">Complete Plan Comparison</h2>
          <p className="text-xs text-[#A0A5B5] mt-2">All plan quotas, resolutions, and platform permissions are enforced in real time.</p>
        </div>

        <div className="overflow-x-auto rounded-3xl border border-white/10 bg-[#0D0F16]/60">
          <table className="w-full text-left text-xs border-collapse">
            <thead>
              <tr className="border-b border-white/10 bg-[#0D0F16]">
                <th className="p-4 font-black text-[#A0A5B5] uppercase text-[10px]">Plan Feature</th>
                {plans.map((p) => (
                  <th key={p.id} className={`p-4 font-black text-center ${p.id === 'pro' ? 'text-[#D4FF24]' : 'text-white'}`}>
                    <div>{p.name}</div>
                    <div className="text-[11px] font-bold text-[#A0A5B5] mt-0.5">
                      {p.is_custom_pricing ? (p.price_local || 'Negotiable') : `$${p.price_usd}/mo`}
                    </div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-white/5">
              <tr>
                <td className="p-4 font-bold text-white">Monthly Credits</td>
                {plans.map((p) => (
                  <td key={p.id} className={`p-4 text-center font-extrabold ${p.id === 'pro' ? 'text-[#D4FF24]' : 'text-white'}`}>
                    {p.is_custom_pricing ? 'Custom' : `${Number(p.credits || 0).toLocaleString()} credits`}
                  </td>
                ))}
              </tr>
              <tr>
                <td className="p-4 font-bold text-white">Supported Image Resolutions</td>
                {plans.map((p) => (
                  <td key={p.id} className="p-4 text-center text-white font-semibold">
                    {(p.supported_resolutions || ['1K', '2K', '4K']).join(', ')}
                  </td>
                ))}
              </tr>
              <tr>
                <td className="p-4 font-bold text-white">Resolution Credit Cost</td>
                {plans.map((p) => (
                  <td key={p.id} className="p-4 text-center text-[#A0A5B5]">
                    1K = 1 • 2K = 2 • 4K = 4
                  </td>
                ))}
              </tr>
              <tr>
                <td className="p-4 font-bold text-white">Active Registered Companies</td>
                {plans.map((p) => (
                  <td key={p.id} className="p-4 text-center text-white font-semibold">
                    {p.is_custom_pricing ? 'Configurable' : `${p.brands || 1} active (replaceable)`}
                  </td>
                ))}
              </tr>
              <tr>
                <td className="p-4 font-bold text-white">Facebook, Instagram &amp; LinkedIn</td>
                {plans.map((p) => {
                  const plats = p.allowed_platforms || []
                  const ok = ['facebook', 'instagram', 'linkedin'].every(k => plats.includes(k))
                  return (
                    <td key={p.id} className={`p-4 text-center font-bold ${ok ? 'text-emerald-400' : 'text-[#A0A5B5]'}`}>
                      {ok ? 'Included' : `${plats.length} selected`}
                    </td>
                  )
                })}
              </tr>
              <tr>
                <td className="p-4 font-bold text-white">X (Twitter) Publishing</td>
                {plans.map((p) => {
                  const ok = (p.allowed_platforms || []).includes('twitter') || Boolean(p.x_allowed)
                  return (
                    <td key={p.id} className={`p-4 text-center font-bold ${ok ? 'text-emerald-400' : 'text-rose-400'}`}>
                      {p.is_custom_pricing ? 'Configurable' : (ok ? 'Included' : 'Not Available')}
                    </td>
                  )
                })}
              </tr>
              <tr>
                <td className="p-4 font-bold text-white">TikTok Publishing</td>
                {plans.map((p) => {
                  const ok = (p.allowed_platforms || []).includes('tiktok')
                  return (
                    <td key={p.id} className={`p-4 text-center font-bold ${ok ? 'text-emerald-400' : 'text-rose-400'}`}>
                      {p.is_custom_pricing ? 'Configurable' : (ok ? 'Included' : 'Not Available')}
                    </td>
                  )
                })}
              </tr>
              <tr>
                <td className="p-4 font-bold text-white">Monthly Credit Rollover</td>
                {plans.map((p) => (
                  <td key={p.id} className="p-4 text-center text-[#A0A5B5]">
                    Resets monthly (unused expire)
                  </td>
                ))}
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      {/* Optional On-Demand Credit Pack */}
      <section className="max-w-4xl mx-auto px-6 pb-24">
        <div className="p-7 rounded-3xl bg-gradient-to-r from-[#0D0F16] to-[#1558C9]/20 border border-white/10 flex flex-col md:flex-row items-center justify-between gap-6">
          <div className="space-y-1.5 text-center md:text-left">
            <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-[#D4FF24]/10 border border-[#D4FF24]/30 text-[#D4FF24] text-[10px] font-black uppercase">
              Optional Top-Up
            </div>
            <h3 className="text-lg font-black text-white">Need a custom Enterprise package or extra capacity?</h3>
            <p className="text-xs text-[#A0A5B5] max-w-md leading-relaxed">
              Paid subscribers can request on-demand top-ups or contact our team anytime to tailor an Enterprise credit &amp; multi-company plan.
            </p>
          </div>
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setEnterpriseModalOpen(true)}
              className="px-5 py-3 rounded-xl bg-[#D4FF24] hover:bg-[#bfe61f] text-black font-extrabold text-xs transition whitespace-nowrap shadow-xl"
            >
              Contact Enterprise Sales
            </button>
            <button
              type="button"
              onClick={handleBuyCreditPack}
              className="px-4 py-3 rounded-xl bg-white/10 hover:bg-white/15 border border-white/15 text-white font-bold text-xs transition whitespace-nowrap"
            >
              Request Top-Up
            </button>
          </div>
        </div>
      </section>

      {/* Enterprise Contact Inquiry Modal */}
      {enterpriseModalOpen && (
        <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="w-full max-w-lg bg-[#0D0F16] border border-white/15 rounded-3xl p-6 sm:p-7 shadow-2xl space-y-4 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between border-b border-white/10 pb-3">
              <div>
                <span className="text-[10px] font-black uppercase tracking-wider text-[#4C8DFF]">Custom Pricing</span>
                <h3 className="text-lg font-extrabold text-white">Contact Us — Enterprise Plan</h3>
              </div>
              <button
                type="button"
                onClick={() => setEnterpriseModalOpen(false)}
                className="p-1.5 rounded-lg text-[#A0A5B5] hover:text-white"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <p className="text-xs text-[#A0A5B5] leading-relaxed">
              Tell us your monthly visual volume, social platforms, and number of companies. We&apos;ll configure a custom Enterprise plan tailored to your team.
            </p>

            <form onSubmit={handleEnterpriseSubmit} className="space-y-3.5 text-xs">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="space-y-1">
                  <label className="font-bold text-[#A0A5B5]">Your Name *</label>
                  <input
                    type="text"
                    required
                    value={entForm.contact_name}
                    onChange={e => setEntForm({ ...entForm, contact_name: e.target.value })}
                    placeholder="Jane Doe"
                    className="w-full bg-[#05060A] border border-white/10 rounded-xl px-3 py-2.5 text-white focus:outline-none focus:border-[#4C8DFF]"
                  />
                </div>
                <div className="space-y-1">
                  <label className="font-bold text-[#A0A5B5]">Work Email *</label>
                  <input
                    type="email"
                    required
                    value={entForm.contact_email}
                    onChange={e => setEntForm({ ...entForm, contact_email: e.target.value })}
                    placeholder="you@company.com"
                    className="w-full bg-[#05060A] border border-white/10 rounded-xl px-3 py-2.5 text-white focus:outline-none focus:border-[#4C8DFF]"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div className="space-y-1">
                  <label className="font-bold text-[#A0A5B5]">Company / Agency</label>
                  <input
                    type="text"
                    value={entForm.company_name}
                    onChange={e => setEntForm({ ...entForm, company_name: e.target.value })}
                    placeholder="Acme Corp"
                    className="w-full bg-[#05060A] border border-white/10 rounded-xl px-3 py-2.5 text-white focus:outline-none focus:border-[#4C8DFF]"
                  />
                </div>
                <div className="space-y-1">
                  <label className="font-bold text-[#A0A5B5]">Est. Credits / Mo</label>
                  <input
                    type="number"
                    min={100}
                    value={entForm.expected_monthly_credits}
                    onChange={e => setEntForm({ ...entForm, expected_monthly_credits: e.target.value })}
                    className="w-full bg-[#05060A] border border-white/10 rounded-xl px-3 py-2.5 text-white focus:outline-none focus:border-[#4C8DFF]"
                  />
                </div>
                <div className="space-y-1">
                  <label className="font-bold text-[#A0A5B5]">Active Companies</label>
                  <input
                    type="number"
                    min={1}
                    value={entForm.companies_needed}
                    onChange={e => setEntForm({ ...entForm, companies_needed: e.target.value })}
                    className="w-full bg-[#05060A] border border-white/10 rounded-xl px-3 py-2.5 text-white focus:outline-none focus:border-[#4C8DFF]"
                  />
                </div>
              </div>

              <div className="space-y-1.5">
                <label className="font-bold text-[#A0A5B5] block">Required Social Platforms</label>
                <div className="flex flex-wrap gap-1.5">
                  {ALL_PLATFORM_KEYS.map((pk) => {
                    const active = entForm.platforms_needed.includes(pk)
                    return (
                      <button
                        key={pk}
                        type="button"
                        onClick={() =>
                          setEntForm(prev => ({
                            ...prev,
                            platforms_needed: prev.platforms_needed.includes(pk)
                              ? prev.platforms_needed.filter(x => x !== pk)
                              : [...prev.platforms_needed, pk]
                          }))
                        }
                        className={`px-2.5 py-1 rounded-lg text-[11px] font-bold border transition ${active
                            ? 'bg-emerald-500/20 border-emerald-500/40 text-emerald-300'
                            : 'bg-[#05060A] border-white/10 text-zinc-500'
                          }`}
                      >
                        {PLATFORM_LABELS[pk]}
                      </button>
                    )
                  })}
                </div>
              </div>

              <div className="space-y-1">
                <label className="font-bold text-[#A0A5B5]">Requirements &amp; Notes</label>
                <textarea
                  rows={3}
                  value={entForm.notes}
                  onChange={e => setEntForm({ ...entForm, notes: e.target.value })}
                  placeholder="Share your workflow needs, custom resolution volumes, or billing preferences..."
                  className="w-full bg-[#05060A] border border-white/10 rounded-xl p-3 text-white placeholder:text-zinc-600 focus:outline-none focus:border-[#4C8DFF]"
                />
              </div>

              <div className="flex flex-col sm:flex-row items-center justify-between gap-3 pt-2 border-t border-white/10">
                {enterprisePlanObj?.contact_url && (
                  <a
                    href={enterprisePlanObj.contact_url}
                    className="text-[11px] font-bold text-[#4C8DFF] hover:underline flex items-center gap-1"
                  >
                    <Mail className="h-3.5 w-3.5" />
                    Direct email inquiry
                  </a>
                )}
                <div className="flex items-center gap-2 w-full sm:w-auto ml-auto">
                  <button
                    type="button"
                    onClick={() => setEnterpriseModalOpen(false)}
                    className="flex-1 sm:flex-initial px-4 py-2.5 rounded-xl border border-white/10 hover:bg-white/5 font-bold text-white transition"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={submittingEnterprise}
                    className="flex-1 sm:flex-initial px-5 py-2.5 rounded-xl bg-[#D4FF24] hover:bg-[#bfe61f] text-black font-black transition disabled:opacity-50"
                  >
                    {submittingEnterprise ? 'Sending...' : 'Request Custom Quote'}
                  </button>
                </div>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
