from faker import Faker

from app.config import settings
from data_generation.providers.corporate_provider import (
    CorporateProvider,
)
from data_generation.providers.indian_location_provider import (
    IndianLocationProvider,
)

# Initialize India-centric Faker
fake = Faker(settings.FAKER_LOCALE)

# Reproducible synthetic data
fake.seed_instance(settings.FAKER_SEED)

# Register custom providers
fake.add_provider(CorporateProvider)
fake.add_provider(IndianLocationProvider)


# Project-wide data standards
COUNTRY = settings.FAKER_COUNTRY
REGION = settings.FAKER_REGION
CURRENCY = settings.FAKER_CURRENCY
TIMEZONE = settings.FAKER_TIMEZONE
DATE_FORMAT = settings.FAKER_DATE_FORMAT
DATASET_MODE = settings.FAKER_DATASET_MODE
H3_RESOLUTION = settings.H3_RESOLUTION