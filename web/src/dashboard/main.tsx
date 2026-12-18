import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { RouterProvider, createBrowserRouter } from 'react-router'
import '../styles/base.css'
import '../styles/components.css'
import './dashboard.css'
import { Layout } from './Layout'
import { Loading, NotFound, RouteError } from './Status'
import { NotFoundError } from './api'
import { ApiError } from './http'

// cada página é carregada só quando é aberta
const page = (load: () => Promise<{ default: React.ComponentType }>) => async () => ({ Component: (await load()).default })

const router = createBrowserRouter(
  [
    // páginas públicas (sem sessão)
    { path: 'login', lazy: page(() => import('./auth/LoginPage')), errorElement: <RouteError /> },
    { path: 'registo', lazy: page(() => import('./auth/RegisterPage')), errorElement: <RouteError /> },
    // tudo o resto exige sessão: o Layout manda para /login se não houver
    {
      element: <Layout />,
      errorElement: <RouteError />,
      hydrateFallbackElement: <Loading />,
      children: [
        { index: true, lazy: page(() => import('./pages/DayPage')) },
        { path: 'dia/:date', lazy: page(() => import('./pages/DayPage')) },
        { path: 'sessao/:id', lazy: page(() => import('./pages/SessionPage')) },
        { path: 'evolucao', lazy: page(() => import('./pages/EvolutionPage')) },
        { path: 'stats', lazy: page(() => import('./pages/StatsPage')) },
        { path: 'conta', lazy: page(() => import('./pages/AccountPage')) },
        { path: '*', element: <NotFound /> },
      ],
    },
  ],
  { basename: '/app' },
)

const queryClient = new QueryClient({
  defaultOptions: { queries: { staleTime: 60_000, retry: (n, e) => !(e instanceof NotFoundError) && !(e instanceof ApiError && e.status < 500) && n < 2 } },
})

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  </StrictMode>,
)
