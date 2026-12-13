'use client'

import { useState, useEffect } from 'react'
import Link from 'next/link'
import { usePathname, useRouter } from 'next/navigation'
import { 
  LayoutDashboard, 
  Lightbulb, 
  Calendar, 
  Settings, 
  LogOut, 
  Sparkles,
  Zap,
  Menu,
  X,
  User,
  BarChart3,
  ShieldAlert,
  CheckCircle2
} from 'lucide-react'
import Cookies from 'js-cookie'
import { getProfile, getUserCredits } from '@/lib/api'
import BottomNav from '@/components/shared/BottomNav'
import BrandSwitcher from '@/components/layout/BrandSwitcher'
import NotificationBell from '@/components/notifications/NotificationBell'
import BrandfluxLogo from '@/components/shared/BrandfluxLogo'

export default function DashboardLayout({
  children,
}: {
  children: React.ReactNode
}) {
  const pathname = usePathname()
  const router = useRouter()
  const [isMobileMenuOpen, setIsMobileMenuOpen] = useState(false)
  const [userEmail, setUserEmail] = useState('')
  const [userPlan, setUserPlan] = useState('FREE')
  const [userRole, setUserRole] = useState('user')
  const [isApprover, setIsApprover] = useState(false)
  const [isNonPayment, setIsNonPayment] = useState(false)
  const [creditBalance, setCreditBalance] = useState<number | null>(null)
  const [isLowBalance, setIsLowBalance] = useState(false)
  
  const isOnboarding = pathname === '/onboarding'

  useEffect(() => {
    const verifyAuth = async () => {
      let token = null
      if (typeof window !== 'undefined') {
        token = localStorage.getItem('brandflux_token') || sessionStorage.getItem('brandflux_token')
      }

      if (!token) {
        Cookies.remove('brandflux_token')
        Cookies.remove('brandflux_onboarding_complete')
        if (typeof window !== 'undefined') {
          localStorage.removeItem('brandflux_token')
          sessionStorage.removeItem('brandflux_token')
        }
        router.push('/login')
        return
      }

      try {
        const profile = await getProfile()
        if (profile && profile.user) {
          const userRole = profile.user.role || 'user'
          const isAppr = Boolean(profile.user?.is_approver || profile.brand_role === 'approver' || profile.user?.brand_role === 'approver')
          setIsApprover(isAppr)
          setUserEmail(profile.user.email)
          const isNonPay = Boolean(profile.user?.is_non_payment)
          setIsNonPayment(isNonPay)
          setUserPlan(isNonPay ? 'ENTERPRISE' : (isAppr ? 'APPROVER' : (profile.user.plan ? profile.user.plan.toUpperCase() : 'BASIC')))
          setUserRole(userRole)
          document.cookie = `brandflux_brand_role=${isAppr ? 'approver' : 'creator'}; path=/; max-age=604800;`

          // Approvers belong to their parent creator's brand and have access to Approvals & Content Calendar
          const isAllowedApproverPath =
            pathname === '/approvals' ||
            pathname.startsWith('/approvals/') ||
            pathname === '/calendar' ||
            pathname.startsWith('/calendar/')
          if (isAppr && !isAllowedApproverPath) {
            router.replace('/approvals')
            return
          }

          // Admin users must never open user routes - redirect immediately to /admin
          if (userRole === 'admin' || userRole === 'support_admin') {
            document.cookie = `brandflux_user_role=${userRole}; path=/; max-age=604800;`
            router.replace('/admin')
            return
          }

          document.cookie = `brandflux_user_role=${userRole}; path=/; max-age=604800;`

          const onboardingComplete = Boolean(profile.brand?.onboarding_complete) || isAppr
          const isCurrentlyOnboarding = pathname === '/onboarding'

          if (!onboardingComplete && !isCurrentlyOnboarding) {
            document.cookie = 'brandflux_onboarding_complete=false; path=/;'
            router.push('/onboarding')
          } else if (onboardingComplete && isCurrentlyOnboarding) {
            document.cookie = 'brandflux_onboarding_complete=true; path=/; max-age=604800;'
            router.push(isAppr ? '/approvals' : '/dashboard')
          }

          // Fetch authoritative credit ledger balance (standard creators only; admin-created unlimited free accounts have no credit display)
          if (!isAppr && !isNonPay) {
            try {
              const credData = await getUserCredits()
              if (credData?.is_non_payment || credData?.is_unlimited) {
                setIsNonPayment(true)
                setUserPlan('ENTERPRISE')
                setCreditBalance(null)
                setIsLowBalance(false)
              } else if (credData && typeof credData.balance === 'number') {
                setCreditBalance(credData.balance)
                setIsLowBalance(Boolean(credData.is_low_balance))
              }
            } catch (credErr) {
              console.error('Failed to load credit balance:', credErr)
            }
          }
        }
      } catch (err: any) {
        console.error('Auth verification failed in layout:', err)
        if (typeof window !== 'undefined') {
          localStorage.removeItem('brandflux_token')
          sessionStorage.removeItem('brandflux_token')
        }
        Cookies.remove('brandflux_token')
        Cookies.remove('brandflux_onboarding_complete')
        router.push('/login')
      }
    }

    verifyAuth()

    const handleCreditsEvent = () => {
      getUserCredits().then((c) => {
        if (c?.is_non_payment || c?.is_unlimited) {
          setIsNonPayment(true)
          setUserPlan('ENTERPRISE')
          setCreditBalance(null)
          setIsLowBalance(false)
        } else if (c && typeof c.balance === 'number') {
          setCreditBalance(c.balance)
          setIsLowBalance(Boolean(c.is_low_balance))
        }
      }).catch(() => {})
    }
    window.addEventListener('brandflux:credits_updated', handleCreditsEvent)
    return () => {
      window.removeEventListener('brandflux:credits_updated', handleCreditsEvent)
    }
  }, [pathname, router])

  const handleLogout = () => {
    Cookies.remove('brandflux_token')
    Cookies.remove('brandflux_onboarding_complete')
    if (typeof window !== 'undefined') {
      localStorage.removeItem('brandflux_token')
      sessionStorage.removeItem('brandflux_token')
    }
    router.push('/login')
  }

  const navItems = isApprover
    ? [
        { icon: CheckCircle2, label: 'Approvals', href: '/approvals' },
        { icon: Calendar, label: 'Content Calendar', href: '/calendar' },
      ]
    : [
        { icon: LayoutDashboard, label: 'Dashboard', href: '/dashboard' },
        { icon: Sparkles, label: 'Create Content', href: '/session' },
        { icon: CheckCircle2, label: 'Approvals', href: '/approvals' },
        { icon: Lightbulb, label: 'Content History', href: '/ideas' },
        { icon: Calendar, label: 'Content Calendar', href: '/calendar' },
        { icon: BarChart3, label: 'Analytics', href: '/analytics' },
        { icon: Settings, label: 'Brand Studio Settings', href: '/settings' },
      ]

  if (isOnboarding) return <>{children}</>

  return (
    <div className="flex min-h-screen bg-bg text-text overflow-x-hidden w-full max-w-[100vw]">
      {/* ─── SIDEBAR ─── */}
      <aside className={`w-64 border-r border-border flex flex-col fixed inset-y-0 z-50 bg-surface transition-transform duration-300 md:translate-x-0 ${
        isMobileMenuOpen ? 'translate-x-0' : '-translate-x-full'
      }`}>
        {/* Sidebar Header */}
        <div className="p-6 flex items-center justify-between border-b border-border">
          <Link href={isApprover ? '/approvals' : '/dashboard'} className="flex items-center gap-3 group" onClick={() => setIsMobileMenuOpen(false)}>
            <BrandfluxLogo size={36} />
            <span className="text-xl font-extrabold tracking-tight text-text group-hover:text-white transition-colors">
              Brandflux
            </span>
          </Link>
          <button 
            onClick={() => setIsMobileMenuOpen(false)}
            className="md:hidden p-1.5 rounded-lg bg-surface-secondary border border-border hover:bg-surface-hover transition"
            aria-label="Close menu"
          >
            <X className="h-5 w-5 text-muted" />
          </button>
        </div>

        {/* Navigation Section */}
        <nav className="flex-1 px-4 space-y-1.5 mt-6 overflow-y-auto">
          {navItems.map((item) => {
            const isActive = pathname === item.href

            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setIsMobileMenuOpen(false)}
                className={`flex items-center gap-3 px-4 py-2.5 rounded-xl transition-all duration-200 text-sm group ${
                  isActive 
                    ? 'bg-surface-secondary text-text border border-border font-bold shadow-sm' 
                    : 'text-muted hover:text-text hover:bg-surface-secondary/70 font-medium'
                }`}
              >
                <item.icon className={`h-4.5 w-4.5 transition-colors ${isActive ? 'text-accent' : 'text-muted group-hover:text-text'}`} />
                <span>{item.label}</span>
              </Link>
            )
          })}
        </nav>

        {/* Sidebar Bottom (User details + Logout) */}
        <div className="p-4 border-t border-border space-y-3">
          <div className="flex items-center gap-3 px-3 py-2.5 rounded-xl bg-surface-secondary border border-border">
            <div className="h-8 w-8 rounded-full bg-primary/20 border border-primary/30 flex items-center justify-center">
              <User className="h-4 w-4 text-text" />
            </div>
            <div className="flex-1 min-w-0">
              <p className="text-xs font-semibold text-text truncate" title={userEmail}>
                {userEmail || 'guest@brandflux.ai'}
              </p>
              <div className="mt-0.5 flex items-center gap-1.5">
                <span className="inline-block h-1.5 w-1.5 rounded-full bg-success" />
                <span className="text-[10px] font-bold text-muted tracking-wider">
                  {isApprover ? 'APPROVER ACCOUNT' : isNonPayment ? 'ENTERPRISE PLAN' : `${userPlan} PLAN`}
                </span>
              </div>
            </div>
          </div>

          {!isApprover && !isNonPayment && (
            <Link
              href="/pricing"
              onClick={() => setIsMobileMenuOpen(false)}
              className="flex w-full items-center justify-center gap-2 px-3 py-2 rounded-xl bg-accent hover:bg-accent-hover text-black font-extrabold text-xs transition shadow-sm"
            >
              <Sparkles className="h-3.5 w-3.5" />
              <span>Upgrade Plan</span>
            </Link>
          )}

          <button
            onClick={handleLogout}
            className="flex w-full items-center gap-3 px-3 py-2 rounded-xl text-muted hover:text-danger hover:bg-danger-muted transition-all duration-200 text-xs font-semibold"
          >
            <LogOut className="h-4 w-4" />
            <span>Logout</span>
          </button>
        </div>
      </aside>

      {/* Mobile Drawer Overlay */}
      {isMobileMenuOpen && (
        <div 
          onClick={() => setIsMobileMenuOpen(false)}
          className="fixed inset-0 bg-black/70 backdrop-blur-sm z-40 md:hidden"
        />
      )}

      {/* ─── MAIN CONTENT ─── */}
      <div className="flex-1 md:ml-64 min-h-screen flex flex-col min-w-0 w-full max-w-full overflow-x-hidden">
        {/* Sticky Header */}
        <header className="h-16 border-b border-border flex items-center justify-between px-3 sm:px-6 md:px-8 sticky top-0 bg-bg/85 backdrop-blur-md z-30 w-full min-w-0">
          <div className="flex items-center gap-2 sm:gap-4 min-w-0 flex-1">
            <button
              onClick={() => setIsMobileMenuOpen(true)}
              className="md:hidden p-2 rounded-xl bg-surface border border-border hover:bg-surface-secondary transition shrink-0"
              aria-label="Open menu"
            >
              <Menu className="h-5 w-5 text-text" />
            </button>
            
            {/* Top-Bar Brand Switcher */}
            <BrandSwitcher />

            <div className="hidden xl:flex items-center gap-2 text-[11px] font-bold text-muted uppercase tracking-wider bg-surface px-3 py-1.5 rounded-full border border-border">
              <span className="inline-block h-1.5 w-1.5 rounded-full bg-success animate-pulse" />
              Live Brand Sync Active
            </div>
          </div>
          
          <div className="flex items-center gap-2 sm:gap-3 shrink-0">
            {/* Post Credits Pill & Upgrade Button (Standard Creators only; hidden for Admin-Created Unlimited Free Accounts) */}
            {!isApprover && !isNonPayment && (
              <>
                <Link
                  href="/settings?tab=billing"
                  prefetch={false}
                  className={`px-2 sm:px-3 py-1 rounded-full border text-[11px] sm:text-xs font-bold flex items-center gap-1 sm:gap-1.5 transition shrink-0 ${
                    creditBalance !== null && creditBalance <= 0
                      ? 'bg-danger/10 border-danger/30 text-danger hover:bg-danger/20'
                      : isLowBalance
                      ? 'bg-amber-500/10 border-amber-500/30 text-amber-400 hover:bg-amber-500/20'
                      : 'bg-surface-secondary border-border text-text hover:border-accent/40'
                  }`}
                  title="Your remaining post credits"
                >
                  <Zap className={`h-3 w-3 shrink-0 ${creditBalance !== null && creditBalance <= 0 ? 'text-danger' : isLowBalance ? 'text-amber-400' : 'text-accent'}`} />
                  <span className="sm:hidden font-extrabold">{creditBalance !== null ? creditBalance : '...'}</span>
                  <span className="hidden sm:inline">{creditBalance !== null ? `${creditBalance} post credits` : '...'}</span>
                </Link>

                <Link
                  href="/pricing"
                  prefetch={false}
                  className="px-2.5 sm:px-3.5 py-1 rounded-full bg-accent hover:bg-accent-hover text-black text-[11px] sm:text-xs font-extrabold flex items-center gap-1 transition shadow-sm shrink-0"
                  title="View Subscription Plans & Upgrade"
                >
                  <Sparkles className="h-3 w-3 shrink-0" />
                  <span>Upgrade</span>
                </Link>
              </>
            )}

            {/* In-App Notification Center Bell */}
            <NotificationBell />

            <div className={`hidden sm:flex px-2.5 sm:px-3 py-1 rounded-full border text-[11px] sm:text-xs font-bold items-center gap-1.5 sm:gap-2 shrink-0 ${
              isApprover
                ? 'bg-blue-500/15 border-blue-500/30 text-blue-400'
                : 'bg-surface-secondary border-border text-text'
            }`}>
              <span className={isApprover ? 'text-blue-400' : 'text-accent'}>●</span>
              <span>{isApprover ? 'Approver' : userPlan}</span>
            </div>
          </div>
        </header>

        {/* Main Slot page */}
        <main className="flex-1 p-3 sm:p-5 lg:p-8 pb-24 md:pb-8 max-w-[1600px] w-full mx-auto min-w-0">
          {children}
        </main>
      </div>
      
      {/* Mobile Bottom Navigation */}
      <BottomNav isApprover={isApprover} onLogout={handleLogout} />
    </div>
  )
}
