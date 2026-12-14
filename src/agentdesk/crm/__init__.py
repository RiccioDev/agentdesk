from .base import CRM, CRMError
from .memory import InMemoryCRM
from .odoo import OdooCRM

__all__ = ["CRM", "CRMError", "InMemoryCRM", "OdooCRM"]
