export type ProductVariant = {
  id: number;
  label: string;
  months: number;
  price: number;
  original_price: number | null;
  sku_type: string | null;
  sku_label: string;
  channel_mode: string;
  active: boolean;
};

export type ProductFeature = {
  title: string;
  desc: string;
  icon?: string;
};

export type ProductFaq = { q: string; a: string };

export type Product = {
  id: number;
  slug: string;
  name: string;
  subtitle: string;
  category: string;
  category_label: string;
  brand: string;
  logo_key: string;
  delivery_type: "ACTIVATION_CODE" | "ACCOUNT_CREDENTIALS";
  delivery_label: string;
  badge: string | null;
  tags: string[];
  price: number;
  original_price: number | null;
  /** Seed offset plus real sales; already summed by the API. */
  sold_count: number;
  real_sold_count?: number;
  base_sales_count?: number;
  warranty: string;
  delivery_note: string;
  description: string;
  usage_steps: string[];
  features: ProductFeature[];
  faq: ProductFaq[];
  active: boolean;
  sort_order?: number;
  fulfillment_strategy?: "STOCK" | "JIT_ACCOUNT_RECHARGE" | "CCE_ACCOUNT_KEY" | "RELAY_API_KEY";
  variants: ProductVariant[];
  stock: number | null;
  availability?: "IN_STOCK" | "BACKORDER" | "RESTOCKING";
  availability_label?: string;
  purchasable?: boolean;
};

export type CategoryOption = {
  key: string;
  label: string;
  count: number;
};

export type ProductsResponse = {
  items: Product[];
  total: number;
  page: number;
  page_size: number;
  categories: CategoryOption[];
  delivery_options: { key: string; label: string }[];
};

export type Delivery = {
  id: number;
  kind: "ACTIVATION_CODE" | "ACCOUNT_CREDENTIALS" | "CCE_DELIVERY_KEY" | "RELAY_API_KEY";
  payload: string | null;
  payload_hint: string | null;
  code_status: string | null;
  redeemed_at: string | null;
  created_at: string;
};

export type OrderItem = {
  id: number;
  product_id: number;
  variant_id: number | null;
  product_name: string;
  spec_label: string;
  logo_key: string;
  brand: string;
  unit_price: number;
  quantity: number;
  delivery_type: string;
  sku_type: string | null;
  deliveries: Delivery[];
  delivered: boolean;
};

export type TimelineStep = {
  key: string;
  label: string;
  at: string | null;
  done: boolean;
};

export type Order = {
  order_no: string;
  email: string;
  amount: number;
  discount_amount: number;
  coupon_code: string | null;
  status: string;
  status_label: string;
  payment_provider: string | null;
  payment_label: string;
  payment_address?: string | null;
  payment_amount?: number | null;
  payment_currency?: string | null;
  payment_network?: string | null;
  stock_pending: boolean;
  created_at: string;
  expires_at: string | null;
  paid_at: string | null;
  delivered_at: string | null;
  items: OrderItem[];
  timeline: TimelineStep[];
};

export type BrandInfo = {
  crypto_enabled: boolean;
  crypto_ready?: boolean;
  crypto_provider?: string;
  crypto_coins: string[];
  crypto_coin_options?: { key: string; label: string }[];
  stripe_enabled?: boolean;
  stripe_live?: boolean;
  stripe_cny_per_usd?: number;
  payment_mode: string;
  mock_payment_enabled: boolean;
  support_wechat: string;
  support_hours: string;
};

export type OrderCreateResult = {
  order: Order;
  payment_method: string;
  user_token: string;
  user_email: string;
  account_created: boolean;
};

export type UserLoginResult = {
  token: string;
  expires_in: number;
  email: string;
};

export type UserProfile = {
  id: number;
  email: string;
  created_at: string;
  last_login_at: string | null;
};

export type PaymentIntent = {
  provider: string;
  qr_content: string;
  pay_url: string;
  trade_no: string;
  mock: boolean;
  expires_in: number;
  order_no: string;
  amount: number;
  payment_address?: string;
  payment_amount?: number;
  payment_currency?: string;
  network?: string;
  expires_at?: string;
};

export type RedeemVerify = {
  valid: boolean;
  code: string;
  sku_type: string;
  sku_label: string;
  product_name: string;
  status: string;
  status_label: string;
  bound_email_masked: string | null;
  session_kind: "chatgpt" | "claude" | "gemini";
  requires_session?: boolean;
  /** SMS codes open the receipt workbench instead of the charge wizard. */
  sms?: boolean;
  redeemable: boolean;
  channel_mode: string;
};

export type RedeemPrecheck = {
  eligible: boolean;
  verdict?: string;
  account_email: string;
  current_plan: string;
  message: string;
  warning: string | null;
  session_kind: "chatgpt" | "claude" | "gemini";
  requires_session?: boolean;
  plan_expires_at?: string | null;
  session_expires_at?: string | null;
  expires_at: string;
};

export type RedeemStep = {
  key: string;
  label: string;
  status: "done" | "active" | "waiting" | "failed";
};

export type RedeemTask = {
  task_id: string;
  state: string;
  progress_percent: number;
  step_message: string;
  steps: RedeemStep[];
  error_code: string | null;
  error_message: string | null;
  /** Operator-only page text captured on a failed self-VCC run. */
  error_detail?: string | null;
  has_evidence?: boolean;
  evidence_name?: string | null;
  target_email: string;
  session_kind: string;
  sku_label: string;
  code_status: string;
  can_retry: boolean;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
};

export type AdminStats = {
  orders_total: number;
  revenue_today: number;
  pending_orders: number;
  delivery_success_rate: number;
  codes_total: number;
  codes_unused: number;
  codes_locked: number;
  codes_used: number;
  tasks_total: number;
  tasks_success: number;
  tasks_failed: number;
  manual_review: number;
  stock_pending_orders?: number;
};

export type AdminOverview = {
  stats: AdminStats;
  unit_economics?: {
    window_days: number;
    paid_orders_period: number;
    revenue_period_cny: number;
    estimated_cost_cny: number;
    estimated_profit_cny: number;
    gross_margin_percent: number;
    avg_order_value_cny: number;
    repeat_buyer_rate_percent: number;
    channel_breakdown: Record<string, number>;
    affiliate_partners: number;
    affiliate_commission_cny: number;
  };
  trend: { date: string; key: string; count: number }[];
  channels: {
    name: string;
    status: string;
    label: string;
    mode?: string;
    detail?: string;
  }[];
  latest_orders: Order[];
};

export type AdminOrderList = {
  items: Order[];
  total: number;
  page: number;
  page_size: number;
};

export type AdminCode = {
  id: number;
  code: string;
  sku_type: string;
  sku_label: string;
  channel_mode: string;
  preferred_region: string;
  status: string;
  status_label: string;
  bound_email_masked: string | null;
  product_name: string;
  note: string;
  created_at: string;
  used_at: string | null;
};

export type AdminCodeList = {
  items: AdminCode[];
  total: number;
  page: number;
  page_size: number;
  stats: {
    total: number;
    unused: number;
    locked: number;
    used: number;
    disabled: number;
  };
  sku_options: { key: string; label: string }[];
};

export type AdminTask = RedeemTask & {
  target_email_full: string;
  attempts: number;
  upstream_order_no: string | null;
  vcc_card_id: number | null;
  state_label: string;
};

export type AdminTaskList = {
  items: AdminTask[];
  total: number;
  page: number;
  page_size: number;
};

export type AdminCard = {
  id: number;
  provider: string;
  card_bin: string;
  card_masked: string;
  exp_month: string;
  exp_year: string;
  holder_name: string;
  has_ph_billing: boolean;
  three_ds_email_masked: string | null;
  available_balance: number;
  reserved_balance: number;
  max_bind_count: number;
  current_bind_count: number;
  failed_count: number;
  consecutive_failures: number;
  cooling_down: boolean;
  cooldown_until: string | null;
  last_error: string | null;
  is_locked: boolean;
  total_used_count: number;
  status: string;
  status_label: string;
  created_at: string;
};

export type AdminCardList = {
  items: AdminCard[];
  summary: {
    total: number;
    active: number;
    suspended: number;
    available: number;
    cooling: number;
    exhausted: number;
    closed: number;
  };
};

export type AdminCardPoolSummary = {
  total: number;
  active: number;
  available: number;
  exhausted: number[];
  suspended: number[];
  closed: number;
  available_balance_usd: number;
  reserved_balance_usd: number;
  watermark: number;
  locked: number;
  cooling: number;
  today_self: number;
  today_upstream: number;
  today_fallback: number;
  routing_policy: string;
  pending_close: { id: number; card_masked: string; balance: number; binds: string }[];
};

export type AdminProduct = Product & {
  account_stock: number;
};

export type AdminProductList = {
  items: AdminProduct[];
  /** Selectable SKU keys for activation-code products. */
  sku_options?: { key: string; label: string }[];
};

export type FeishuEventOption = {
  key: string;
  label: string;
  description: string;
  severity: "info" | "success" | "warning" | "error";
};

export type NotificationLogItem = {
  id: number;
  event: string;
  title: string;
  status: string;
  error: string;
  created_at: string;
};

export type AdminSettings = {
  values: Record<string, string | number | boolean>;
  secret_configured: Record<string, boolean>;
  payment_ready: boolean;
  stripe_ready?: boolean;
  crypto_ready: boolean;
  upstream_ready: boolean;
  support_ready: boolean;
  feishu_ready: boolean;
  sms_ready?: boolean;
  callbacks: { alipay: string; wechat: string; stripe?: string; nowpayments: string };
  feishu_event_options: FeishuEventOption[];
  recent_notifications: NotificationLogItem[];
};
