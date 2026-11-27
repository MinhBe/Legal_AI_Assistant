// @ts-check
// Frontend fixture views pinned to G00/contract_v1.md §2–3, §5. Not a shared schema.
/** @typedef {{case_id: string, state: 'INTAKE'|'OPEN', version: number}} MatterSummary */
/** @typedef {{kind: string, staged_ref: string, evidence_refs: readonly string[]}} UploadMetadataInput */
/** @typedef {{artifact_id: string, version_id: string, manifest_hash: string, state: 'DRAFT'}} UploadMetadataOutput */
/** @typedef {{method: 'GET'|'POST', path: string, keys: readonly string[], headers: readonly string[], response: readonly string[]}} Binding */
/** @typedef {{title: string, hint: string, mode: 'OFFLINE'|'DISABLED_IN_V1', binding?: Binding}} ScreenAction */

const LegalBStories = (() => {
  /** @type {Readonly<MatterSummary>} */
  const matter = Object.freeze({ case_id: 'CASE-FIXTURE-OPEN', state: 'OPEN', version: 1 });
  /** @type {Readonly<UploadMetadataInput>} */
  const uploadInput = Object.freeze({ kind: 'fixture-document', staged_ref: 'STAGED-NOT-ISSUED', evidence_refs: Object.freeze([]) });
  const contractVersion = 'legal-agentic-b/v1.0.0';
  const casePath = '/api/v1/orgs/{org_id}/cases/{case_id}';
  /** @type {Record<string, ScreenAction>} */
  const actions = {
    intake: { title: 'Gửi yêu cầu', hint: 'Intake của khách chưa có API v1 (G00-CR-11).', mode: 'DISABLED_IN_V1' },
    progress: { title: 'Xem tiến độ thật', hint: 'Không có projection cho khách hoặc quyền tải bản phát hành trong v1 (G00-CR-10 / CR-09).', mode: 'DISABLED_IN_V1' },
    summary: { title: 'Đọc tóm tắt nội bộ', hint: 'Mẫu OPEN độc lập. Khi nối API: assigned_lawyer, matter.read, grant hiện hành; đọc ETag từ phản hồi.', mode: 'OFFLINE', binding: { method: 'GET', path: casePath, keys: [], headers: [], response: ['case_id', 'state', 'version'] } },
    upload: { title: 'Ghi metadata tài liệu', hint: 'Chưa kết nối. Cần grant matter.draft.write trên OPEN đã clear và staged_ref được cấp; không có tải bytes trong v1.', mode: 'OFFLINE', binding: { method: 'POST', path: `${casePath}/artifacts`, keys: ['kind', 'staged_ref', 'evidence_refs'], headers: ['Idempotency-Key', 'If-Match'], response: ['artifact_id', 'version_id', 'manifest_hash', 'state'] } },
    review: { title: 'Duyệt bản này', hint: 'Đối chiếu là bước riêng; quyết định task và evidence guard chưa có binding (G00-CR-07 / CR-08).', mode: 'DISABLED_IN_V1' },
    assign: { title: 'Giao lại công việc', hint: 'Grant/cắt grant là nội bộ; không có HTTP route v1 để chuyển Task hoặc đọc workforce.', mode: 'DISABLED_IN_V1' },
    run: { title: 'Chạy thí nghiệm', hint: 'G00 không có API experiment, queue/status hoặc trace read. Không phát sinh lần chạy.', mode: 'DISABLED_IN_V1' },
  };
  // Not a wire DTO: only static editorial labels for disabled-in-v1 stories.
  const cards = Object.freeze([
    Object.freeze({ title: 'Xác minh mốc chấm dứt hợp đồng', group: 'Cần bổ sung', owner: 'Luật sư B (mẫu)', agenda: 'Trước buổi đối chiếu', note: 'Mốc do kịch bản đặt, không phải hạn pháp lý.' }),
    Object.freeze({ title: 'Đối chiếu tài liệu đã nhận', group: 'Chờ đối chiếu', owner: 'Luật sư D (mẫu)', agenda: 'Buổi đối chiếu tiếp theo', note: 'Chỉ là kế hoạch mẫu; không có phân công thật.' }),
  ]);
  const roleInfo = Object.freeze({
    customer: ['01 / KHÁCH HÀNG', 'Tiếp nhận và theo dõi'],
    lawyer: ['02 / LUẬT SƯ', 'Hồ sơ và bàn duyệt'],
    admin: ['03 / QUẢN LÝ', 'Điều phối công việc'],
    engineering: ['04 / KỸ THUẬT', 'Thí nghiệm và truy vết'],
  });
  const stateText = Object.freeze({
    loading: ['Đang tải dữ liệu mẫu', 'Chưa có kết quả để hiển thị.'],
    error: ['Không đọc được dữ liệu', 'Không thay kết quả lỗi bằng hồ sơ mẫu. Chọn tình huống khác để tiếp tục kiểm thử.'],
    permission: ['Không thể mở nội dung', 'Không có dữ liệu, số lượng hay chi tiết nào được hiển thị cho tình huống này.'],
    empty: ['Chưa có mục nào', 'Nguồn đã trả kết quả rỗng; không phải lỗi tải.'],
    'no-evidence': ['Chưa có căn cứ phù hợp', 'Cần bổ sung mốc sự kiện và đối chiếu nguồn theo ngày áp dụng trước khi duyệt hoặc phát hành.'],
  });
  return Object.freeze({ contractVersion, matter, uploadInput, actions, cards, roleInfo, stateText });
})();
