# Copyright (c) 2026, GreyCube and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


class GCAIConversation(Document):
	def before_insert(self):
		if not self.user:
			self.user = frappe.session.user
		if not self.title:
			self.title = "New chat"
