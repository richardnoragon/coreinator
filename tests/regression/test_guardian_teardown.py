"""Weak references can outlive the guardian's underlying Qt object."""

from PyQt5 import sip
from PyQt5.QtWidgets import QWidget
from src.core.guardian.component_guardian import ComponentGuardian


def test_component_callback_after_guardian_deletion(qapp):
    guardian = ComponentGuardian()
    widget = QWidget()
    component_id = guardian.register_component(widget, "test")
    callback = guardian._component_destroyed_callback(component_id)
    guardian._health_check_timer.stop()
    sip.delete(guardian)
    callback(None)
    assert component_id not in guardian._components
    widget.close()
