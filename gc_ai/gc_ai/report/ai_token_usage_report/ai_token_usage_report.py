# Copyright (c) 2026, GreyCube and contributors
# For license information, please see license.txt

import frappe
from frappe import _


def execute(filters=None):
	columns, data = [], []
	return columns, data


def execute_snapshot_report(filters: dict | None = None):
	"""Return columns and data for the report.

	This is the main entry point for snapshot report. When 'Synced
	Report' is enabled in report, framework will call this method
	every time the report is refreshed or a filter is updated. It
	accepts the same filters as normal execute. But a utility method -
	get_latest_sync, is also imported.

	"""
	from frappe.database.duckdb.database import get_latest_sync

	columns, data = [], []
	return columns, data


def get_columns(filters=None):
	columns = [
		{
			"fieldname": "user",
			"label":_("User"),
			"fieldtype": "Link",
			"options": "User",
			"width":"150"
		},
		{
			"fieldname": "total_tokens",
			"label":_("Total Tokens"),
			"fieldtype": "Float",
			"width":"150"
		},
		{
			"fieldname": "model",
			"label":_("Model"),
			"fieldtype": "Data",
			"width":"150"
		},
	]
	return columns

