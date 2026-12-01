import { createBrowserRouter } from 'react-router'

import { AppLayout } from '../components/AppLayout'
import { GuestOnly, RequireAuth } from './guards'
import { LoginPage } from '../pages/LoginPage'
import { DashboardPage } from '../pages/DashboardPage'
import { PatientsPage } from '../pages/PatientsPage'
import { NotFoundPage } from '../pages/NotFoundPage'

export const router = createBrowserRouter([
  {
    Component: GuestOnly,
    children: [{ path: 'login', Component: LoginPage }],
  },
  {
    Component: RequireAuth,
    children: [
      {
        Component: AppLayout,
        children: [
          { index: true, Component: DashboardPage },
          { path: 'patients', Component: PatientsPage },
        ],
      },
    ],
  },
  { path: '*', Component: NotFoundPage },
])