from enum import Enum


class UserRole(str, Enum):
    EMPLOYEE = "employee"
    TECHNICIAN = "technician"
    ADMINISTRATOR = "administrator"


class TicketPriority(str, Enum):
    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"


class TicketStatus(str, Enum):
    OPEN = "Open"
    IN_PROGRESS = "In Progress"
    RESOLVED = "Resolved"


class AssetStatus(str, Enum):
    AVAILABLE = "Available"
    ASSIGNED = "Assigned"
    IN_REPAIR = "In Repair"
    RETIRED = "Retired"


class HardwareAssetStatus(str, Enum):
    AVAILABLE = "Available"
    ASSIGNED = "Assigned"
    RETIRED = "Retired"
