// Mirrors apps/health_centers/serializers.py.

export interface HealthCenter {
  id: number
  name: string
  barangay: string
  municipality: string
  province: string
  is_active: boolean
}
