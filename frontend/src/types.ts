export interface User {
  id: number
  username: string
  runner_status: string
  credit_score: number
}
export interface Session { user: User; token: string }
export interface Bid {
  id: number
  runner_id: number
  runner_name: string
  runner_rating: number
  quoted_fee_cents: number | null
  eta_minutes: number
  status: string
}
export interface TaskDetail {
  id: number
  title: string
  requester_id: number
  status: string
  deadline: string
  reward_cents: number
  pickup_location: string
  dropoff_location: string
  my_bid: Bid | null
}
