from enum import Enum


class UserRole(str, Enum):
    CUSTOMER = "CUSTOMER"
    STAFF = "STAFF"
    ADMIN = "ADMIN"


STAFF_ROLES = frozenset({UserRole.STAFF.value, UserRole.ADMIN.value})


class UserStatus(str, Enum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    # The account was erased on request. The row survives so past orders
    # keep a customer, but it carries no personal data any more.
    DELETED = "DELETED"


class OtpPurpose(str, Enum):
    CUSTOMER_LOGIN = "CUSTOMER_LOGIN"
    ADMIN_LOGIN = "ADMIN_LOGIN"

class AuthProvider(str, Enum):
    GOOGLE = "GOOGLE"
    EMAIL = "EMAIL"  # a proven email address (Google, or a verified email sign-up)
    PASSWORD = "PASSWORD"  # an email + password sign-up; subject = the email, unique per brand


class CustomerTokenPurpose(str, Enum):
    VERIFY_EMAIL = "VERIFY_EMAIL"
    RESET_PASSWORD = "RESET_PASSWORD"

OTP_LENGTH = 6
OTP_EXPIRE_MINUTES = 5
OTP_MAX_ATTEMPTS = 5
