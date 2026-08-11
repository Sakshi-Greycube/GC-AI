frappe.pages["gc-ai-faq"].on_page_load = function (wrapper) {
	var page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("AI FAQ"),
		single_column: true,
	});

	page.add_button(__("Open GC AI Chat"), () => frappe.set_route("gc-ai"), {
		btn_type: "primary",
	});

	render_faq(page.main);
};

function render_faq($container) {
	const faqs = [
		{
			q: __("What is GC AI?"),
			a: __(
				"GC AI is a chat assistant built into this site. You can ask it questions in plain language and it can read (and, when you allow it, update) your Frappe data to help answer them. Open it from the {0} page.",
				[`<a href="/app/gc-ai">${__("GC AI")}</a>`]
			),
		},
		{
			q: __("Which AI models can I talk to?"),
			a: __(
				"Whichever Claude and/or OpenAI models your administrator has enabled in GC AI Settings. Use the model picker in the chat window to switch between them at any time — different conversations can use different models."
			),
		},
		{
			q: __("How do I get an API key?"),
			a: __(
				"You can generate an API key from the respective AI provider’s console and add it to GC AI Settings: {0} for Claude models, or {1} for OpenAI models.<br> Note that both providers require you to purchase credits on their platform before an API key will work — a free account alone isn't enough.",
				[
					`<b><a href="https://console.anthropic.com/settings/keys" target="_blank" rel="noopener noreferrer">console.anthropic.com</a></b>`,
					`<b><a href="https://platform.openai.com/api-keys" target="_blank" rel="noopener noreferrer">platform.openai.com</a></b>`,
				]
			),
		},
		{
			q: __("Can GC AI see or change data I'm not allowed to access?"),
			a: __(
				"No. Every request runs strictly under your own Frappe user permissions — the same roles, permission rules, and record-level restrictions that apply everywhere else in the system. GC AI never acts with Administrator-level access on your behalf."
			),
		},
		{
			q: __("Will it make changes to my data without asking?"),
			a: __(
				"For anything destructive — deleting, submitting, cancelling, or otherwise changing a record — GC AI will confirm with you before it acts. Read-only questions (\"show me\", \"how many\", \"summarize\") are answered directly."
			),
		},
		{
			q: __("Where are my conversations stored?"),
			a: __(
				"Each conversation and message is saved against your user account in this site's database, visible only to you. You can start a new conversation at any time from the sidebar in the chat window."
			),
		},
		{
			q: __("Can I delete a conversation?"),
			a: __(
				"Yes — use the delete option next to a conversation in the sidebar of the GC AI chat page. This removes that conversation and its messages permanently."
			),
		},
		{
			q: __("Is my data sent anywhere outside this site?"),
			a: __(
				"Your messages, and any data GC AI reads to answer them, are sent to the AI provider (Anthropic or OpenAI) you've selected, in order to generate a response — the same way any AI chat tool works. No data is shared beyond that provider call."
			),
		},
		{
			q: __("I got an error talking to the AI provider — what do I do?"),
			a: __(
				"This usually means the provider's API key isn't configured, has run out of credit, or the selected model is temporarily unavailable. Try switching models from the picker, or contact your administrator to check GC AI Settings."
			),
		},
		{
			q: __("Who configures GC AI for this site?"),
			a: __(
				"Your System Manager / administrator configures enabled models, API keys, and access restrictions in GC AI Settings. If you need a new model enabled or access granted, reach out to them."
			),
		},
	];

	const $wrap = $(`<div class="gc-ai-faq"></div>`).appendTo($container);

	$wrap.append(`
		<style>
			.gc-ai-faq { max-width: 760px; margin: 0 auto; padding: 10px 0 40px; }
			.gc-ai-faq ul { list-style: none; padding: 0; margin: 0; }
			.gc-ai-faq li {
				padding: 12px 0;
				border-bottom: 1px solid var(--border-color);
			}
			.gc-ai-faq .faq-question {
				font-weight: 600;
				color: var(--text-color);
				margin-bottom: 6px;
			}
			.gc-ai-faq .faq-answer {
				color: var(--text-muted);
				line-height: 1.5;
			}
		</style>
	`);

	const $list = $(`<ol></ol>`).appendTo($wrap);

	faqs.forEach((item) => {
		$(`
			<li>
				<div class="faq-question">${item.q}</div>
				<div class="faq-answer">${item.a}</div>
			</li>
		`).appendTo($list);
	});
}
