from .base import CRM, CRMError
from .json_crm import JsonCRM
from .memory import InMemoryCRM
from .odoo import OdooCRM

__all__ = ["CRM", "CRMError", "InMemoryCRM", "JsonCRM", "OdooCRM"]
