from typing import ClassVar

from faker.providers import BaseProvider


class CorporateProvider(BaseProvider):

    BRANDS = (
        "Avenstra",
        "Nexvanta",
        "Veltrion",
        "Transviora",
        "Orvanta",
        "Medviora",
        "Axentra",
        "Noventra",
        "Quantivora",
        "Stratvion",
        "Veridanta",
        "Optivanta",
    )

    BUSINESS_TYPES = (
        "Supply Chain Solutions",
        "Integrated Logistics",
        "Industrial Supplies",
        "Retail Enterprises",
        "Distribution Services",
        "Global Freight Solutions",
        "Industrial Technologies",
        "Manufacturing Solutions",
        "Commercial Enterprises",
        "Logistics Infrastructure",
    )

    COMPANY_SUFFIXES = (
        "Pvt. Ltd.",
        "Ltd.",
        "LLP",
    )

    FACILITY_TYPES = (
        "Distribution Centre",
        "Fulfilment Centre",
        "Regional Logistics Hub",
        "Industrial Storage Facility",
        "Integrated Logistics Park",
        "Central Distribution Centre",
        "Cold Storage Facility",
    )

    DEPARTMENT_ROLES: ClassVar[dict[str, tuple[str, ...]]] = {
        "Warehouse Operations": (
            "Senior Warehouse Manager",
            "Warehouse Operations Executive",
            "Warehouse Supervisor",
        ),
        "Supply Chain Management": (
            "Supply Chain Analyst",
            "Supply Chain Manager",
            "Procurement Specialist",
        ),
        "Inventory Management": (
            "Inventory Control Manager",
            "Inventory Analyst",
            "Stock Control Executive",
        ),
        "Logistics Operations": (
            "Logistics Planning Manager",
            "Transport Operations Manager",
            "Distribution Executive",
        ),
        "Strategic Planning": (
            "Geospatial Planning Analyst",
            "Space Planning Specialist",
        ),
        "Risk and Compliance": (
            "Risk Management Specialist",
            "Quality Assurance Manager",
        ),
        "Business Intelligence": (
            "Demand Forecasting Analyst",
            "Business Intelligence Analyst",
        ),
    }

    def corporate_brand(self):
        return self.random_element(self.BRANDS)

    def corporate_company(self, brand=None):
        brand = brand or self.corporate_brand()
        business = self.random_element(self.BUSINESS_TYPES)
        suffix = self.random_element(self.COMPANY_SUFFIXES)

        return f"{brand} {business} {suffix}"

    def corporate_warehouse(self, city, brand=None):
        brand = brand or self.corporate_brand()
        facility = self.random_element(self.FACILITY_TYPES)

        return f"{brand} {city} {facility}"

    def corporate_department(self):
        return self.random_element(
            tuple(self.DEPARTMENT_ROLES)
        )

    def corporate_designation(self, department=None):
        department = department or self.corporate_department()

        return self.random_element(
            self.DEPARTMENT_ROLES[department]
        )

    def corporate_email(self, full_name, brand):
        username = ".".join(
            full_name.lower().split()
        )

        domain = brand.lower().replace(" ", "")

        return f"{username}@{domain}.example"
