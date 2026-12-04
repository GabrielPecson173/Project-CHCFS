import { createBrowserRouter } from 'react-router'

import { AppLayout } from '../components/AppLayout'
import { GuestOnly, RequireAuth } from './guards'
import { LoginPage } from '../pages/LoginPage'
import { DashboardPage } from '../pages/DashboardPage'
import { PatientsPage } from '../pages/PatientsPage'
import { PatientDetailPage } from '../pages/PatientDetailPage'
import { AppointmentsPage } from '../pages/AppointmentsPage'
import { FollowUpsPage } from '../pages/FollowUpsPage'
import { FollowUpDetailPage } from '../pages/FollowUpDetailPage'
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
        ],
      },
    ],
  },
  { path: '*', Component: NotFoundPage },
])