from decimal import Decimal
from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, ConfigDict, EmailStr, Field

class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=128)

class LoginRequest(BaseModel):
    email: EmailStr
    password: str
    otp_code: str | None = Field(default=None, min_length=6, max_length=6)

class GoogleLoginRequest(BaseModel):
    id_token: str = Field(min_length=20, max_length=10000)

class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    email: EmailStr
    full_name: str
    two_factor_enabled: bool = False
    email_verified: bool = False
    profile_photo_url: str | None = None

class ProfileUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    profile_photo_url: str | None = Field(default=None, max_length=500)

class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserResponse

class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=20)

class SessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    expires_at: datetime
    revoked_at: datetime | None
    created_at: datetime

class TwoFactorCode(BaseModel):
    code: str = Field(min_length=6, max_length=6, pattern="^[0-9]{6}$")

class TwoFactorSetupResponse(BaseModel):
    enabled: bool
    secret: str
    otpauth_uri: str

class EmailRequest(BaseModel):
    email: EmailStr

class ActionTokenResponse(BaseModel):
    accepted: bool
    development_token: str | None = None

class VerifyTokenRequest(BaseModel):
    token: str = Field(min_length=20)

class PasswordResetRequest(VerifyTokenRequest):
    new_password: str = Field(min_length=8, max_length=128)

class ReceiptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    filename: str
    content_type: str
    raw_text: str
    merchant_name: str | None
    receipt_date: datetime | None
    total_amount: Decimal | None
    suggested_category: str | None
    status: str
    storage_key: str | None = None

class ReceiptConfirm(BaseModel):
    account_id: UUID
    category_id: UUID | None = None
    description: str = Field(min_length=2, max_length=240)
    amount: Decimal | None = Field(default=None, gt=Decimal("0"), max_digits=18, decimal_places=2)

class NotificationCreate(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    body: str = Field(min_length=2, max_length=500)
    kind: str = Field(default="general", max_length=30)

class NotificationResponse(NotificationCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    read_at: datetime | None
    created_at: datetime

class DeviceTokenCreate(BaseModel):
    token: str = Field(min_length=10, max_length=512)
    platform: str = Field(pattern="^(android|ios|windows|web)$")

class DeviceTokenResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    token: str
    platform: str
    active: bool

class UserSettingsUpdate(BaseModel):
    currency: str = Field(default="COP", min_length=3, max_length=3)
    language: str = Field(default="es-CO", min_length=2, max_length=10)
    timezone: str = Field(default="America/Bogota", min_length=3, max_length=50)
    hide_balances: bool = False

class UserSettingsResponse(UserSettingsUpdate):
    model_config = ConfigDict(from_attributes=True)

class AccountCreate(BaseModel):
    institution_name: str = Field(min_length=2, max_length=120)
    name: str = Field(min_length=2, max_length=120)
    account_type: str = Field(min_length=2, max_length=40)
    balance: Decimal = Field(default=Decimal("0"), max_digits=18, decimal_places=2)
    currency: str = Field(default="COP", min_length=3, max_length=3)

class AccountResponse(AccountCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    is_active: bool

class AccountUpdate(BaseModel):
    institution_name: str | None = Field(default=None, min_length=2, max_length=120)
    name: str | None = Field(default=None, min_length=2, max_length=120)
    account_type: str | None = Field(default=None, min_length=2, max_length=40)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    is_active: bool | None = None

class InstitutionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    name: str

class DashboardResponse(BaseModel):
    net_worth: Decimal
    available_balance: Decimal
    account_count: int
    monthly_income: Decimal = Decimal("0")
    monthly_expenses: Decimal = Decimal("0")
    currency: str = "COP"
    total_debt: Decimal = Decimal("0")
    accumulated_savings: Decimal = Decimal("0")
    savings_capacity: Decimal = Decimal("0")
    budget_available: Decimal = Decimal("0")
    expense_by_category: dict[str, Decimal] = Field(default_factory=dict)
    previous_month_income: Decimal = Decimal("0")
    previous_month_expenses: Decimal = Decimal("0")
    upcoming_payments: list[dict] = Field(default_factory=list)
    latest_transactions: list[dict] = Field(default_factory=list)

class DashboardHistoryPoint(BaseModel):
    month: str
    net_flow: Decimal
    cumulative_flow: Decimal

class CategoryCreate(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    kind: str = Field(default="expense", pattern="^(income|expense)$")

class CategoryResponse(CategoryCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    is_active: bool

class TransactionCreate(BaseModel):
    account_id: UUID
    category_id: UUID | None = None
    kind: str = Field(pattern="^(income|expense)$")
    amount: Decimal = Field(gt=Decimal("0"), max_digits=18, decimal_places=2)
    description: str = Field(min_length=2, max_length=240)
    occurred_at: datetime | None = None
    tags: str | None = Field(default=None, max_length=500)

class TransactionResponse(TransactionCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    recurring_id: UUID | None = None

class RecurringTransactionCreate(BaseModel):
    account_id: UUID
    category_id: UUID | None = None
    kind: str = Field(pattern="^(income|expense)$")
    amount: Decimal = Field(gt=Decimal("0"), max_digits=18, decimal_places=2)
    description: str = Field(min_length=2, max_length=240)
    frequency: str = Field(default="monthly", pattern="^(daily|weekly|monthly|yearly)$")
    next_occurrence: datetime
    tags: str | None = Field(default=None, max_length=500)

class RecurringTransactionResponse(RecurringTransactionCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    active: bool

class AttachmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    transaction_id: UUID
    filename: str
    content_type: str
    storage_key: str
    created_at: datetime

class TransactionSplitCreate(BaseModel):
    category_id: UUID | None = None
    description: str = Field(min_length=2, max_length=240)
    amount: Decimal = Field(gt=Decimal("0"), max_digits=18, decimal_places=2)

class TransactionSplitResponse(TransactionSplitCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    transaction_id: UUID

class TransferCreate(BaseModel):
    source_account_id: UUID
    destination_account_id: UUID
    amount: Decimal = Field(gt=Decimal("0"), max_digits=18, decimal_places=2)
    description: str = Field(default="Transferencia", min_length=2, max_length=240)
    occurred_at: datetime | None = None

class TransferResponse(TransferCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID

class BudgetCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    amount: Decimal = Field(gt=Decimal("0"), max_digits=18, decimal_places=2)
    starts_on: datetime
    ends_on: datetime
    category_id: UUID | None = None
    account_id: UUID | None = None
    alert_50: bool = True
    alert_75: bool = True
    alert_90: bool = True
    alert_100: bool = True

class BudgetResponse(BudgetCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    used_amount: Decimal = Decimal("0.00")
    remaining_amount: Decimal = Decimal("0.00")
    usage_percent: Decimal = Decimal("0.00")

class BudgetTemplateRequest(BaseModel):
    monthly_income: Decimal = Field(gt=Decimal("0"), max_digits=18, decimal_places=2)
    starts_on: datetime
    ends_on: datetime

class SavingsGoalCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    target_amount: Decimal = Field(gt=Decimal("0"), max_digits=18, decimal_places=2)
    deadline: datetime | None = None
    periodic_contribution: Decimal = Field(default=Decimal("0"), ge=Decimal("0"), max_digits=18, decimal_places=2)
    priority: str = Field(default="medium", pattern="^(low|medium|high)$")

class SavingsContributionCreate(BaseModel):
    amount: Decimal = Field(gt=Decimal("0"), max_digits=18, decimal_places=2)
    contributed_at: datetime | None = None
    note: str | None = Field(default=None, max_length=240)

class SavingsContributionResponse(SavingsContributionCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    goal_id: UUID

class SavingsGoalResponse(SavingsGoalCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    saved_amount: Decimal
    progress_percent: Decimal = Decimal("0.00")
    recommended_periodic_contribution: Decimal = Decimal("0.00")

class DebtCreate(BaseModel):
    creditor: str = Field(min_length=2, max_length=120)
    debt_type: str = Field(min_length=2, max_length=40)
    initial_amount: Decimal = Field(gt=Decimal("0"), max_digits=18, decimal_places=2)
    monthly_rate_percent: Decimal = Field(default=Decimal("0"), ge=Decimal("0"), max_digits=10, decimal_places=6)
    installments: int = Field(gt=0, le=600)
    start_date: datetime
    due_date: datetime | None = None
    monthly_payment: Decimal = Field(gt=Decimal("0"), max_digits=18, decimal_places=2)

class DebtResponse(DebtCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    outstanding_amount: Decimal
    annual_effective_rate_percent: Decimal = Decimal("0.00")
    status: str

class DebtPaymentCreate(BaseModel):
    amount: Decimal = Field(gt=Decimal("0"), max_digits=18, decimal_places=2)

class DebtPaymentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    debt_id: UUID
    amount: Decimal
    principal_amount: Decimal
    interest_amount: Decimal
    paid_at: datetime

class AmortizationRequest(BaseModel):
    principal: Decimal = Field(gt=Decimal("0"), max_digits=18, decimal_places=2)
    monthly_rate_percent: Decimal = Field(ge=Decimal("0"), max_digits=10, decimal_places=6)
    monthly_payment: Decimal = Field(gt=Decimal("0"), max_digits=18, decimal_places=2)
    extra_payment: Decimal = Field(default=Decimal("0"), ge=Decimal("0"), max_digits=18, decimal_places=2)

class AmortizationRow(BaseModel):
    installment: int
    payment: Decimal
    interest: Decimal
    principal: Decimal
    balance: Decimal

class AmortizationResponse(BaseModel):
    estimated_installments: int
    total_interest: Decimal
    schedule: list[AmortizationRow]

class SubscriptionCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    amount: Decimal = Field(gt=Decimal("0"), max_digits=18, decimal_places=2)
    currency: str = Field(default="COP", min_length=3, max_length=3)
    frequency: str = Field(default="monthly", pattern="^(weekly|monthly|yearly)$")
    next_renewal: datetime
    notes: str | None = Field(default=None, max_length=500)

class SubscriptionResponse(SubscriptionCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    active: bool

class ReminderCreate(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    due_at: datetime
    kind: str = Field(default="general", max_length=30)

class ReminderResponse(ReminderCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    completed: bool

class CalendarEvent(BaseModel):
    title: str
    due_at: datetime
    kind: str
    amount: Decimal | None = None
    source_id: UUID | None = None

class AiQuery(BaseModel):
    question: str = Field(min_length=2, max_length=500)
    conversation_id: UUID | None = None

class AiResponse(BaseModel):
    answer: str
    data: dict
    disclaimer: str = "Información educativa basada en tus datos; no constituye asesoramiento financiero profesional."
    conversation_id: UUID | None = None

class AiMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    role: str
    content: str
    created_at: datetime

class AiConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    title: str
    created_at: datetime
    updated_at: datetime
    messages: list[AiMessageResponse] = Field(default_factory=list)

class CsvImportRequest(BaseModel):
    csv_data: str = Field(min_length=1, max_length=2_000_000)

class ImportPreviewResponse(BaseModel):
    batch_id: UUID
    status: str
    valid_rows: int
    duplicate_rows: int
    errors: list[str]
    preview: list[dict]

class ImportCommitResponse(BaseModel):
    batch_id: UUID
    imported_rows: int
    skipped_duplicates: int
    status: str

class SyncOperationRequest(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=120)
    operation_kind: str = Field(pattern="^(transaction|transfer)$")
    payload: dict

class SyncBatchRequest(BaseModel):
    operations: list[SyncOperationRequest] = Field(min_length=1, max_length=100)

class SyncOperationResponse(BaseModel):
    idempotency_key: str
    status: str
    result_id: UUID | None = None

class SyncBatchResponse(BaseModel):
    results: list[SyncOperationResponse]
