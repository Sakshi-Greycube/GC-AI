# Copyright (c) 2026, GreyCube and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import add_months, today


def execute(filters=None):
	columns = get_columns()
	data = get_data(filters)
	return columns, data


def get_data(filters=None):
	filters = filters or {}
	conditions = ["DATE(me.creation) BETWEEN %(from_date)s AND %(to_date)s"]

	if filters.get("user"):
		conditions.append("me.owner = %(user)s")

	return frappe.db.sql(
		f"""
		SELECT
			me.owner,
			me.model,
			SUM(me.input_tokens) AS input_tokens,
			SUM(me.output_tokens) AS output_tokens,
			SUM(me.cache_creation_tokens) AS cache_creation_tokens,
			SUM(me.cache_read_tokens) AS cache_read_tokens,
			SUM(me.input_tokens + me.output_tokens + me.cache_creation_tokens + me.cache_read_tokens) AS total_tokens
		FROM
			`tabGC AI Message` AS me
		WHERE {" AND ".join(conditions)}
		GROUP BY
			me.owner,
			me.model
		ORDER BY
			total_tokens DESC
		""",
		{
			"from_date": filters.get("from_date") or add_months(today(), -1),
			"to_date": filters.get("to_date") or today(),
			"user": filters.get("user"),
		},
		as_dict=True,
	)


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
			"fieldname": "owner",
			"label": _("User"),
			"fieldtype": "Link",
			"options": "User",
			"width": 200,
		},
		{
			"fieldname": "model",
			"label": _("Model"),
			"fieldtype": "Data",
			"width": 250,
		},
		{
			"fieldname": "total_tokens",
			"label": _("Total Tokens"),
			"fieldtype": "Int",
			"width": 130,
		},
	]
	return columns

