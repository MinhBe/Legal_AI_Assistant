/** Fixture hư cấu cho store hồ sơ dùng chung (UI-003a).
 *
 *  Bốn hồ sơ gốc `HS-1042`, `HS-1041`, `HS-1040`, `HS-1039`; ba hồ sơ
 *  `WAITING_REVIEW`, riêng `HS-1040` ở `NEEDS_INFO`. `HS-1042` nối
 *  `KH-001` → `LS-01` → `TR-2048` và mang hai `source_refs` của handoff.
 *
 *  Mọi ID, tên, mốc thời gian và nội dung là dữ liệu minh họa. Tham chiếu pháp
 *  lý chưa kiểm chứng nên luôn gắn `[cần đối chiếu]`; không có nội dung luật,
 *  ngày hiệu lực hay dữ liệu thật. Hàm tạo mới toàn bộ object mỗi lần gọi để
 *  các store độc lập và fixture không bị sửa.
 */

import type { AgentPlan, Assignee, Case, PlanStep, Trace, WorkspaceSnapshot } from "../types";

function makeSteps(prefix: string, labels: string[], checkedFirst = false): PlanStep[] {
  return labels.map((label, index) => ({
    id: `${prefix}-${index + 1}`,
    label,
    checked: checkedFirst && index === 0,
  }));
}

export function createMockWorkspaceSnapshot(): WorkspaceSnapshot {
  const assignees: Assignee[] = [
    { assignee_id: "LS-01", name: "Luật sư 01" },
    { assignee_id: "LS-02", name: "Luật sư 02" },
    { assignee_id: "LS-03", name: "Luật sư 03" },
  ];

  const cases: Case[] = [
    {
      case_id: "HS-1042",
      customer_id: "KH-001",
      customer_display_name: "Khách A",
      topic: "Tranh chấp chấm dứt hợp đồng",
      current_step: "LAWYER_REVIEW",
      updated_at: "2026-11-23T09:30:00+07:00",
      assignee_id: "LS-01",
      trace_id: "TR-2048",
      source_refs: ["DOC-2019-36", "DOC-2019-41"],
      status: "WAITING_REVIEW",
      risk_level: "HIGH",
      detail: {
        summary:
          "Khách yêu cầu bồi thường sau khi hợp đồng lao động bị chấm dứt; AI đã tổng hợp dữ kiện và chuẩn bị kế hoạch để luật sư kiểm tra.",
        facts: [
          "Ngày ký hợp đồng, ngày chấm dứt, mức lương và nghĩa vụ báo trước cần đối chiếu bản gốc.",
          "Lý do chấm dứt và thông báo của doanh nghiệp chưa được xác minh.",
        ],
        legal_basis: ["DOC-2019-36 · [cần đối chiếu]", "DOC-2019-41 · [cần đối chiếu]"],
        missing_info: "Tài liệu chứng minh lý do chấm dứt và thông báo của doanh nghiệp.",
      },
      info_request_note: null,
    },
    {
      case_id: "HS-1041",
      customer_id: "KH-002",
      customer_display_name: "Khách B",
      topic: "Trợ cấp thôi việc",
      current_step: "LAWYER_REVIEW",
      updated_at: "2026-11-23T08:15:00+07:00",
      assignee_id: "LS-02",
      trace_id: "TR-2047",
      source_refs: ["DOC-2019-46"],
      status: "WAITING_REVIEW",
      risk_level: "MEDIUM",
      detail: {
        summary:
          "Khách hỏi về trợ cấp thôi việc sau khi nghỉ việc; AI đã chuẩn bị dữ kiện và kế hoạch để luật sư rà soát.",
        facts: [
          "Thời gian làm việc và mức lương làm căn cứ tính trợ cấp cần đối chiếu bảng lương gốc.",
          "Thời điểm chấm dứt quan hệ lao động chưa có xác nhận.",
        ],
        legal_basis: ["DOC-2019-46 · [cần đối chiếu]"],
        missing_info: "Bảng lương và quyết định chấm dứt quan hệ lao động.",
      },
      info_request_note: null,
    },
    {
      case_id: "HS-1040",
      customer_id: "KH-003",
      customer_display_name: "Khách C",
      topic: "Thiếu ngày ký hợp đồng",
      current_step: "INFO_REQUESTED",
      updated_at: "2026-11-22T16:40:00+07:00",
      assignee_id: "LS-01",
      trace_id: "TR-2046",
      source_refs: [],
      status: "NEEDS_INFO",
      risk_level: "MEDIUM",
      detail: {
        summary:
          "Hồ sơ chưa đủ mốc thời gian để đối chiếu; AI dừng ở bước yêu cầu bổ sung thay vì tự kết luận.",
        facts: [
          "Chưa có ngày ký hợp đồng trong tệp khách gửi.",
          "Các mốc khác chỉ là bản tóm tắt, chưa có bản gốc.",
        ],
        legal_basis: [],
        missing_info: "Ngày ký hợp đồng và bản scan hợp đồng gốc.",
      },
      info_request_note: "Bổ sung ngày ký hợp đồng và bản scan hợp đồng gốc.",
    },
    {
      case_id: "HS-1039",
      customer_id: "KH-004",
      customer_display_name: "Khách D",
      topic: "Đơn khiếu nại kỷ luật",
      current_step: "LAWYER_REVIEW",
      updated_at: "2026-11-22T14:05:00+07:00",
      assignee_id: "LS-03",
      trace_id: "TR-2045",
      source_refs: ["DOC-2019-41"],
      status: "WAITING_REVIEW",
      risk_level: "LOW",
      detail: {
        summary:
          "Khách gửi đơn khiếu nại quyết định kỷ luật; AI đã tóm tắt và chuẩn bị kế hoạch kiểm tra cho luật sư.",
        facts: [
          "Trình tự xử lý kỷ luật và thời hạn khiếu nại cần đối chiếu hồ sơ gốc.",
          "Biên bản và quyết định kỷ luật chưa được đính kèm.",
        ],
        legal_basis: ["DOC-2019-41 · [cần đối chiếu]"],
        missing_info: "Biên bản xử lý kỷ luật và quyết định kỷ luật.",
      },
      info_request_note: null,
    },
  ];

  const traces: Trace[] = [
    {
      trace_id: "TR-2048",
      case_id: "HS-1042",
      message_id: "MSG-2048",
      timestamp: "2026-11-23T09:28:00+07:00",
    },
    {
      trace_id: "TR-2047",
      case_id: "HS-1041",
      message_id: "MSG-2047",
      timestamp: "2026-11-23T08:12:00+07:00",
    },
    {
      trace_id: "TR-2046",
      case_id: "HS-1040",
      message_id: "MSG-2046",
      timestamp: "2026-11-22T16:36:00+07:00",
    },
    {
      trace_id: "TR-2045",
      case_id: "HS-1039",
      message_id: "MSG-2045",
      timestamp: "2026-11-22T14:02:00+07:00",
    },
  ];

  const plans: AgentPlan[] = [
    {
      plan_id: "PLAN-1042",
      case_id: "HS-1042",
      version: 1,
      approval_status: "DRAFT",
      steps: makeSteps(
        "HS-1042",
        [
          "Rà soát hồ sơ và chứng cứ",
          "Xác minh loại hợp đồng và mốc thời gian",
          "Tổng hợp phương án và rủi ro",
          "Soạn bản nháp gửi khách hàng",
        ],
        true,
      ),
      note: "",
    },
    {
      plan_id: "PLAN-1041",
      case_id: "HS-1041",
      version: 1,
      approval_status: "DRAFT",
      steps: makeSteps("HS-1041", [
        "Đối chiếu thời gian làm việc",
        "Kiểm tra mức lương và các khoản đã trả",
        "Tính trợ cấp theo nguồn đã đối chiếu [cần đối chiếu]",
        "Chuẩn bị bản nháp trả lời khách",
      ]),
      note: "",
    },
    {
      plan_id: "PLAN-1040",
      case_id: "HS-1040",
      version: 1,
      approval_status: "DRAFT",
      steps: makeSteps("HS-1040", [
        "Xác định mốc thời gian còn thiếu",
        "Yêu cầu khách bổ sung bản gốc",
        "Tạm dừng duyệt đến khi đủ hồ sơ",
      ]),
      note: "",
    },
    {
      plan_id: "PLAN-1039",
      case_id: "HS-1039",
      version: 1,
      approval_status: "DRAFT",
      steps: makeSteps("HS-1039", [
        "Đọc đơn khiếu nại và quyết định kỷ luật",
        "Đối chiếu trình tự xử lý [cần đối chiếu]",
        "Đề xuất hướng phản hồi",
        "Soạn bản nháp trả lời khách",
      ]),
      note: "",
    },
  ];

  return { cases, assignees, traces, plans };
}
