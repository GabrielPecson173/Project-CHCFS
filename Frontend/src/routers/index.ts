import { createBrowserRouter } from 'react-router'

import { AppLayout } from '../components/AppLayout'
import { GuestOnly, RequireAuth, RequireSettingsAccess, RequireSystemAdmin } from './guards'
import { LoginPage } from '../pages/LoginPage'
import { DashboardPage } from '../pages/DashboardPage'
import { PatientsPage } from '../pages/PatientsPage'
import { PatientDetailPage } from '../pages/PatientDetailPage'
import { AppointmentsPage } from '../pages/AppointmentsPage'
import { FollowUpsPage } from '../pages/FollowUpsPage'
import { FollowUpDetailPage } from '../pages/FollowUpDetailPage'
import { NotificationsPage } from '../pages/NotificationsPage'
import { InboxPage } from '../pages/InboxPage'
import { AccountsPage } from '../pages/AccountsPage'
import { SettingsPage } from '../pages/SettingsPage'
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
          { path: 'patients/:patientId', Component: PatientDetailPage },
          { path: 'appointments', Component: AppointmentsPage },
          { path: 'follow-ups', Component: FollowUpsPage },
          { path: 'follow-ups/:followUpId', Component: FollowUpDetailPage },
          { path: 'notifications', Component: NotificationsPage },
          { path: 'inbox', Component: InboxPage },
          {
            Component: RequireSystemAdmin,
            children: [{ path: 'accounts', Component: AccountsPage }],
          },
          {
            Component: RequireSettingsAccess,
            children: [{ path: 'settings', Component: SettingsPage }],
          },
        ],
      },
    ],
  },
  { path: '*', Component: NotFoundPage },
])