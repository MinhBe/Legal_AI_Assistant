"use strict";

function diagnosticLink(key, url) {
  const link = $(`diagnostics-${key}`);
  link.removeAttribute("href");
  if (url && /^https?:\/\/(?:localhost|127\.0\.0\.1|\[::1\])(?::\d+)?\//.test(url)) link.href = url;
  link.hidden = !link.hasAttribute("href");
}

function resetDiagnostics() {
  $("diagnostics-form").reset();
  $("diagnostics-status").textContent = "";
  $("diagnostics-output").hidden = true;
  for (const key of ["trace", "dataset", "run"]) diagnosticLink(key, null);
}

async function diagnoseTrace() {
  const id = $("diagnostics-id");
  if (!id.reportValidity()) return;
  const row = await (await request(`/diagnose/${id.value}`)).json();
  $("diagnostics-output").textContent = (row.reported_labels.length ? `Nhãn đã ghi: ${row.reported_labels.join(", ")}\n` : "")
    + (row.issues.length ? JSON.stringify(row.issues, null, 2) : `Không thấy tín hiệu tự động. ${row.semantic_suggestion}`);
  $("diagnostics-output").hidden = false;
  diagnosticLink("trace", row.trace_url);
  diagnosticLink("dataset", row.dataset_url);
  diagnosticLink("run", row.dataset_run_url);
}

document.addEventListener("DOMContentLoaded", () => {
  $("diagnostics-check").addEventListener("click", () => act(diagnoseTrace));
  $("diagnostics-form").addEventListener("submit", event => {
    event.preventDefault();
    act(async () => {
      const body = {trace_id: $("diagnostics-id").value, label: $("diagnostics-label").value,
        note: $("diagnostics-note").value, replay_question: $("diagnostics-replay").value.trim() || null};
      const row = await (await request("/feedback", {method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify(body)})).json();
      $("diagnostics-status").textContent = (row.langfuse_synced ? "Đã lưu và gửi Langfuse." : "Đã lưu local; chờ đồng bộ.")
        + (row.replay_available ? "" : " Chưa có câu tái hiện để chấm lại.");
      await diagnoseTrace();
    });
  });
});
