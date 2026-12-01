import type { PayloadAction } from '@reduxjs/toolkit'

import { getErrorMessage } from '../../utils/errors'
import { createAppSlice } from '../../lib/createAppSlice'
import { getCurrentUser, loginRequest, logoutRequest } from '../../services/auth'
import type { Credentials, User } from '../../types/auth'

type AuthState =
  | { status: 'checking' | 'anonymous' | 'unavailable'; user: null }
  | { status: 'authenticated'; user: User }

const initialState = { status: 'checking', user: null } as AuthState

const anonymous: AuthState = { status: 'anonymous', user: null }

export const authSlice = createAppSlice({
  name: 'auth',
  initialState,
  reducers: (create) => ({
    fetchSession: create.asyncThunk(() => getCurrentUser(), {
      pending: (): AuthState => ({ status: 'checking', user: null }),
      fulfilled: (_state, action: PayloadAction<User | null>): AuthState =>
        action.payload
          ? { status: 'authenticated', user: action.payload }
          : anonymous,
      rejected: (): AuthState => ({ status: 'unavailable', user: null }),
    }),
    login: create.asyncThunk(
      async (credentials: Credentials, { rejectWithValue }) => {
        try {
          return await loginRequest(credentials)
        } catch (error) {
          return rejectWithValue(getErrorMessage(error))
        }
      },
      {
        fulfilled: (_state, action): AuthState => ({
          status: 'authenticated',
          user: action.payload,
        }),
      },
    ),
    logout: create.asyncThunk(
      async (_: void, { rejectWithValue }) => {
        try {
          await logoutRequest()
        } catch (error) {
          return rejectWithValue(getErrorMessage(error))
        }
      },
      { fulfilled: (): AuthState => anonymous },
    ),
  }),
  selectors: {
    selectAuthStatus: (state) => state.status,
    selectUser: (state) => state.user,
  },
})

export const { fetchSession, login, logout } = authSlice.actions
export const { selectAuthStatus, selectUser } = authSlice.selectors
