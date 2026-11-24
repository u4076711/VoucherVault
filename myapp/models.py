from django.db import models
from django.utils import timezone
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
import uuid
import datetime
from django.core.validators import RegexValidator

CURRENCY_CHOICES = (
    ('AED', 'AED - UAE Dirham'),
    ('AUD', 'AUD - Australian Dollar'),
    ('BGN', 'BGN - Bulgarian Lev'),
    ('BRL', 'BRL - Brazilian Real'),
    ('CAD', 'CAD - Canadian Dollar'),
    ('CHF', 'CHF - Swiss Franc'),
    ('CNY', 'CNY - Chinese Yuan'),
    ('CZK', 'CZK - Czech Koruna'),
    ('DKK', 'DKK - Danish Krone'),
    ('EUR', 'EUR - Euro'),
    ('GBP', 'GBP - British Pound'),
    ('HKD', 'HKD - Hong Kong Dollar'),
    ('HRK', 'HRK - Croatian Kuna'),
    ('HUF', 'HUF - Hungarian Forint'),
    ('IDR', 'IDR - Indonesian Rupiah'),
    ('ILS', 'ILS - Israeli Shekel'),
    ('INR', 'INR - Indian Rupee'),
    ('JPY', 'JPY - Japanese Yen'),
    ('KRW', 'KRW - South Korean Won'),
    ('MXN', 'MXN - Mexican Peso'),
    ('MYR', 'MYR - Malaysian Ringgit'),
    ('NOK', 'NOK - Norwegian Krone'),
    ('NZD', 'NZD - New Zealand Dollar'),
    ('PHP', 'PHP - Philippine Peso'),
    ('PLN', 'PLN - Polish Zloty'),
    ('RON', 'RON - Romanian Leu'),
    ('RUB', 'RUB - Russian Ruble'),
    ('SEK', 'SEK - Swedish Krona'),
    ('SGD', 'SGD - Singapore Dollar'),
    ('THB', 'THB - Thai Baht'),
    ('TRY', 'TRY - Turkish Lira'),
    ('USD', 'USD - US Dollar'),
    ('ZAR', 'ZAR - South African Rand'),
)

class UserPreference(models.Model):
    SORT_CHOICES = (
        ('expiry_date', 'Expiry Date'),
        ('name', 'Name'),
        ('issue_date', 'Creation Date'),
        ('value', 'Value'),
    )
    SORT_ORDER_CHOICES = (
        ('asc', 'Ascending'),
        ('desc', 'Descending'),
    )
    VIEW_MODE_CHOICES = (
        ('compact', 'Compact'),
        ('standard', 'Standard'),
    )
    
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    show_issue_date = models.BooleanField(default=False)
    show_expiry_date = models.BooleanField(default=True)
    show_value = models.BooleanField(default=True)
    show_description = models.BooleanField(default=True)
    sort_by = models.CharField(max_length=20, choices=SORT_CHOICES, default='expiry_date')
    sort_order = models.CharField(max_length=4, choices=SORT_ORDER_CHOICES, default='asc')
    view_mode = models.CharField(max_length=10, choices=VIEW_MODE_CHOICES, default='compact')
    fixer_api_key = models.CharField(max_length=64, blank=True, null=True, default=None)
    default_currency = models.CharField(max_length=3, choices=CURRENCY_CHOICES, default='EUR')

class Item(models.Model):
    ITEM_TYPES = (
        ('voucher', 'Voucher'),
        ('giftcard', 'Gift Card'),
        ('coupon', 'Coupon'),
        ('loyaltycard', 'Loyalty Card'),
    )
    VALUE_TYPES = (
        ('money', 'Money'),
        ('percentage', 'Percentage'),
        ('multiplier', 'Multiplier'),
    )    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    type = models.CharField(max_length=100, choices=ITEM_TYPES)
    name = models.CharField(max_length=255)
    redeem_code = models.CharField(max_length=255)
    code_type = models.CharField(default="qrcode", max_length=100)
    pin = models.CharField(max_length=25, blank=True, null=True)
    issuer = models.CharField(max_length=255)
    issue_date = models.DateField(default=timezone.now)
    expiry_date = models.DateField()
    description = models.TextField(blank=True, null=True)
    logo_slug = models.CharField(max_length=100, blank=True, null=True, default=None)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    value = models.DecimalField(max_digits=10, decimal_places=2)
    value_type = models.CharField(max_length=20, choices=VALUE_TYPES, default='money')
    is_used = models.BooleanField(default=False)
    qr_code_base64 = models.TextField(blank=True, null=True)
    file = models.FileField(upload_to='database/', blank=True, null=True)
    default_expiry_notification_sent = models.BooleanField(default=False)
    final_expiry_notification_sent = models.BooleanField(default=False)
    tile_color = models.CharField(
        max_length=20,
        blank=True,
        null=True,
        validators=[RegexValidator(regex=r'^#(?:[0-9a-fA-F]{3}){1,2}$', message='Enter a valid hex color.')],
        help_text="Hex code like #FF5733"
    )
    is_pinned = models.BooleanField(default=False)
    currency = models.CharField(max_length=3, choices=CURRENCY_CHOICES, default='EUR')
    website = models.CharField(
        max_length=253,
        blank=True,
        null=True,
        default=None,
        help_text="Shop domain used by the browser extension, e.g. amazon.co.uk",
    )

    def save(self, *args, **kwargs):
        # Fill the shop website from the logo slug when the user left it empty.
        if not self.website and self.logo_slug:
            from .domains import domain_from_logo_slug
            self.website = domain_from_logo_slug(self.logo_slug)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name

class ItemShare(models.Model):
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name='shared_with')
    shared_with_user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='received_items')
    shared_at = models.DateTimeField(auto_now_add=True)
    shared_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='shared_items')

    class Meta:
        unique_together = ('item', 'shared_with_user')

class Transaction(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name='transactions')
    date = models.DateTimeField(default=timezone.now)
    description = models.CharField(max_length=255)
    value = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return f"{self.description} ({self.value})"      

class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    apprise_urls = models.TextField(blank=True, null=True)

    def __str__(self):
        return self.user.username

class AppSettings(models.Model):
    """
    Model for storing API token for authentication.

    This model enforces a singleton pattern to ensure only one set of API settings exists.
    The API token is used for authenticating API requests.

    API Usage:
    - Endpoint: /en/api/get/stats
    - Method: GET
    - Authorization: Requires an API token provided in the `Authorization` header
      in the format: `Authorization: Bearer <API-TOKEN>`
    - Description: Retrieves statistical data about items, users, and issuers.

    Example:
    ```
    curl -H "Authorization: Bearer <API-TOKEN>" http://<your-domain>/api/get/stats
    ```

    Attributes:
    - api_token: A unique token used for API authentication.
    - updated_at: Timestamp of the last update to the API token.

    Methods:
    - regenerate_api_token: Generates a new API token and updates the `updated_at` field.
    """

    api_token = models.CharField(max_length=64, default=uuid.uuid4, unique=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "API Settings"
        verbose_name_plural = "API Settings"

    def regenerate_api_token(self):
        """Generate a new API token."""
        self.api_token = str(uuid.uuid4())  # Ensure it's saved as a string
        self.save()

    def save(self, *args, **kwargs):
        """Override save to enforce singleton behavior and validate the API token."""
        # Ensure only one instance exists
        if not self.pk and AppSettings.objects.exists():
            raise ValueError("Only one AppSettings instance is allowed.")

        # Validate the API token is a valid UUID
        if not isinstance(self.api_token, str):
            self.api_token = str(self.api_token)  # Convert to string if it's a UUID object
        try:
            uuid_obj = uuid.UUID(self.api_token)  # Validate if it's a valid UUID string
            self.api_token = str(uuid_obj)  # Normalize to UUID string format
        except ValueError:
            raise ValueError("The API token must be a valid UUID.")

        super().save(*args, **kwargs)

    def __str__(self):
        return f"API Token (Updated: {self.updated_at})"



class ApiToken(models.Model):
    """Personal API token used by the browser extension.

    Only a SHA-256 hash of the token is stored. The plain token is shown
    to the user once, straight after it is created.
    """
    TOKEN_PREFIX = 'vv_'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='api_tokens')
    name = models.CharField(max_length=100)
    token_hash = models.CharField(max_length=64, unique=True, editable=False)
    prefix = models.CharField(max_length=12, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    last_used_ip = models.GenericIPAddressField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.name} ({self.user.username})"

    @staticmethod
    def hash_token(raw_token):
        import hashlib
        return hashlib.sha256(raw_token.encode('utf-8')).hexdigest()

    @classmethod
    def create_token(cls, user, name, expires_in_days=None):
        """Create a token and return (instance, raw_token)."""
        import secrets
        raw_token = cls.TOKEN_PREFIX + secrets.token_urlsafe(32)
        expires_at = None
        if expires_in_days:
            expires_at = timezone.now() + datetime.timedelta(days=int(expires_in_days))
        instance = cls.objects.create(
            user=user,
            name=name,
            token_hash=cls.hash_token(raw_token),
            prefix=raw_token[:8],
            expires_at=expires_at,
        )
        return instance, raw_token

    @classmethod
    def authenticate(cls, raw_token):
        """Return the active token for raw_token, or None."""
        if not raw_token:
            return None
        try:
            token = cls.objects.select_related('user').get(token_hash=cls.hash_token(raw_token))
        except cls.DoesNotExist:
            return None
        if not token.is_active or not token.user.is_active:
            return None
        return token

    @property
    def is_expired(self):
        return self.expires_at is not None and self.expires_at <= timezone.now()

    @property
    def is_revoked(self):
        return self.revoked_at is not None

    @property
    def is_active(self):
        return not self.is_expired and not self.is_revoked

    def revoke(self):
        if self.revoked_at is None:
            self.revoked_at = timezone.now()
            self.save(update_fields=['revoked_at'])

    def mark_used(self, ip=None):
        self.last_used_at = timezone.now()
        self.last_used_ip = ip or None
        self.save(update_fields=['last_used_at', 'last_used_ip'])
