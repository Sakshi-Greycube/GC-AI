# Copyright (c) 2026, GreyCube and contributors
# For license information, please see license.txt

import frappe


def has_app_permission() -> bool:
	"""Whether the current user can see the GC AI tile on the /apps screen.

	The real access check (provider configured, optional role restriction)
	happens per-request in gc_ai.api.chat._check_access; this only hides the
	app icon for Guest sessions.
	"""
	return frappe.session.user != "Guest"
