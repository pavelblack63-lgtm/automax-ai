from app.employees.models import Employee, EmployeeService
from app.resources.models import Resource, ResourceService
from app.services.models import Service, ServiceCategory


def test_catalog_types_exist():
    assert issubclass(ServiceCategory, object)
    assert issubclass(Service, object)
    assert issubclass(Employee, object)
    assert issubclass(EmployeeService, object)
    assert issubclass(Resource, object)
    assert issubclass(ResourceService, object)
