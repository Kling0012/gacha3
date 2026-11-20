import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { projectsApi } from '@/api'

// Cache project ownership checks to avoid repeated API calls on admin page navigation
const ownershipCache = new Map<number, { isOwner: boolean; timestamp: number }>()
const OWNERSHIP_CACHE_TTL = 5 * 60 * 1000 // 5 minutes

async function checkProjectOwnership(projectId: number): Promise<boolean> {
  const cached = ownershipCache.get(projectId)
  if (cached && Date.now() - cached.timestamp < OWNERSHIP_CACHE_TTL) {
    return cached.isOwner
  }
  try {
    const project = await projectsApi.get(projectId)
    const isOwner = !!project.is_owner
    ownershipCache.set(projectId, { isOwner, timestamp: Date.now() })
    return isOwner
  } catch {
    ownershipCache.delete(projectId)
    return false
  }
}

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    // Auth routes
    {
      path: '/login',
      name: 'login',
      component: () => import('@/views/auth/LoginView.vue'),
      meta: { requiresGuest: true }
    },
    {
      path: '/forgot-password',
      name: 'forgot-password',
      component: () => import('@/views/auth/ForgotPasswordView.vue'),
      meta: { requiresGuest: true }
    },
    {
      path: '/reset-password',
      name: 'reset-password',
      component: () => import('@/views/auth/ResetPasswordView.vue'),
      meta: { requiresGuest: true }
    },
    // Invitation registration (public with token - accessible even when logged in)
    {
      path: '/invite',
      name: 'invite-register',
      component: () => import('@/views/InviteRegisterView.vue'),
      meta: {}
    },

    // Public routes
    {
      path: '/',
      name: 'home',
      redirect: '/my-projects'
    },
    {
      path: '/privacy',
      name: 'privacy-policy',
      component: () => import('@/views/PrivacyPolicyView.vue'),
      meta: {}
    },
    {
      path: '/projects',
      redirect: '/my-projects'
    },
    {
      path: '/projects/create',
      name: 'project-create',
      component: () => import('@/views/ProjectCreateView.vue'),
      meta: { requiresAuth: true }
    },
    {
      path: '/projects/:id',
      name: 'project-detail',
      component: () => import('@/views/ProjectDetailView.vue')
    },

    // User routes (authenticated)
    {
      path: '/my-projects',
      name: 'my-projects',
      component: () => import('@/views/MyProjectsView.vue'),
      meta: { requiresAuth: true }
    },
    {
      path: '/invitations',
      name: 'user-invitations',
      component: () => import('@/views/InvitationsView.vue'),
      meta: { requiresAuth: true }
    },

    // Download route (public with dl_token)
    {
      path: '/dl/:dlToken',
      name: 'target-dl',
      component: () => import('@/views/TargetDLView.vue')
    },

    // Project Admin routes (owner only) — nested under AdminLayout
    {
      path: '/projects/:projectId/admin',
      component: () => import('@/views/admin/AdminLayout.vue'),
      meta: { requiresAuth: true, requiresProjectOwner: true },
      children: [
        {
          path: '',
          name: 'admin-dashboard',
          component: () => import('@/views/admin/AdminDashboardView.vue'),
        },
        {
          path: 'dashboard',
          name: 'admin-dashboard-alt',
          component: () => import('@/views/admin/AdminDashboardView.vue'),
        },
        {
          path: 'files',
          name: 'admin-files',
          component: () => import('@/views/admin/AdminFilesView.vue'),
        },
        {
          path: 'gacha',
          name: 'admin-gacha',
          component: () => import('@/views/admin/AdminGachaView.vue'),
        },
        {
          path: 'tags',
          name: 'admin-tags',
          component: () => import('@/views/admin/AdminTagsView.vue'),
        },
        {
          path: 'gacha-history',
          name: 'admin-gacha-history',
          component: () => import('@/views/admin/AdminGachaHistoryView.vue'),
        },
        {
          path: 'gacha-run',
          name: 'admin-gacha-run',
          component: () => import('@/views/admin/AdminGachaRunView.vue'),
        },
        {
          path: 'targets',
          name: 'admin-targets',
          component: () => import('@/views/admin/AdminTargetsView.vue'),
        },
        {
          path: 'targets/:targetId/files',
          name: 'admin-target-files',
          component: () => import('@/views/admin/AdminTargetFilesView.vue'),
        },
      ]
    },

    // Site Admin routes (super admin only)
    {
      path: '/site-admin',
      name: 'site-admin',
      component: () => import('@/views/SiteAdminView.vue'),
      meta: { requiresAuth: true, requiresSuperAdmin: true }
    },
    {
      path: '/site-admin/users',
      name: 'site-admin-users',
      component: () => import('@/views/SiteAdminUsersView.vue'),
      meta: { requiresAuth: true, requiresSuperAdmin: true }
    },

    // 404
    {
      path: '/:pathMatch(.*)*',
      name: 'not-found',
      component: () => import('@/views/NotFoundView.vue')
    }
  ]
})

// Navigation guard
router.beforeEach(async (to, _from, next) => {
  const authStore = useAuthStore()
  const requiresAuth = Boolean(to.meta.requiresAuth || to.matched.some(r => r.meta.requiresAuth))
  const requiresGuest = Boolean(to.meta.requiresGuest || to.matched.some(r => r.meta.requiresGuest))
  const requiresProjectOwner = Boolean(to.meta.requiresProjectOwner || to.matched.some(r => r.meta.requiresProjectOwner))
  const requiresSuperAdmin = Boolean(to.meta.requiresSuperAdmin || to.matched.some(r => r.meta.requiresSuperAdmin))
  const shouldInitializeAuth = requiresAuth || requiresProjectOwner || requiresSuperAdmin || authStore.hasAuthHint()

  // Public pages without an auth hint do not need to block on /auth/me.
  if (!authStore.initialized && shouldInitializeAuth) {
    await authStore.initialize()
  }

  const isAuthenticated = authStore.isAuthenticated

  // Check if route requires guest (login/register pages)
  if (requiresGuest && isAuthenticated) {
    return next('/my-projects')
  }

  // Check if route requires authentication
  if (requiresAuth && !isAuthenticated) {
    return next('/login')
  }

  // Check if route requires project owner
  if (requiresProjectOwner) {
    if (!isAuthenticated) {
      return next('/login')
    }
    const projectId = Number(to.params.projectId)
    const isOwner = await checkProjectOwnership(projectId)
    if (!isOwner) {
      return next('/my-projects')
    }
  }

  // Check if route requires super admin
  if (requiresSuperAdmin) {
    if (!isAuthenticated) {
      return next('/login')
    }
    if (authStore.user?.site_role !== 'super_admin') {
      return next('/')
    }
  }

  next()
})

export default router
