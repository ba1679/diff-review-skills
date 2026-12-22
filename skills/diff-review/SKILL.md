---
name: diff-review
description: 以固定 SHA 的程式碼證據，對 GitHub PR、分支或版本區間（A → B）做完整 code review，交由獨立 subagent 與 Codex CLI 雙重複核後，提供純審查或附圖解兩種報告，首次使用或 /diff-review init 時設定四組模型與推理強度。報告包含 P0–P3 問題表，完整證據放在詳細檔。使用者說「review 這個 PR」「幫我 CR／審查這個分支」「有證據的 code review」「review PR #123」「review main..feature-x」時使用；只想看懂改動改用 diff-explain；單一檔案或片段的快速意見不使用。需要同時安裝 diff-explain 與 diff-crosscheck。
---

# Diff 有證據審查

串接改動理解、審查與獨立雙重複核，只回傳統整後的最終報告；審查標準以受審 repo 自身規範為準，本 skill 提供通用基準，所有人類可讀輸出使用繁體中文。

React／Next.js 改動按需採用另行安裝的 `vercel-react-best-practices` 與 `vercel-composition-patterns`，補充效能與元件設計判準；缺少來源時揭露涵蓋限制，不阻止既有審查。

文中的 `agents/`、`rules/`、`templates/` 路徑皆相對於本 skill 目錄。

# SOP

## Phase 0 -- 初始化

1. READ 先讀取 `rules/init.md`。預設含圖解，`/diff-review --no-diagram <目標>` 僅本次略過解說和畫圖，`--diagram` 明確啟用。自動辨識 Claude Code 或 Codex，依宿主分別初始化與保存偏好。init 只詢問當前宿主的四組模型與強度，依規則讀取偏好、完成首次設定或 init 重設，並套用本次覆寫。後續各階段依該規則派發。

## Phase 1 -- 固定範圍與選擇性解說

1. READ 定位已安裝的 `diff-explain`（以下稱 E）。兩種模式均沿用使用者提供的 PR URL、base / head、比較方式與未提交改動要求。缺少 E 或固定範圍失敗時說明並停止。
2. DELEGATE `diagram=true` 時，以 `explain` 設定派發 subagent 執行 `/diff-explain`，交付 E 的絕對路徑與上述輸入，取得執行目錄。
3. WRITE `diagram=false` 時跳過解說 agent。主 agent 只依 E/SKILL.md 的 Phase 1 和 E/rules/scope-resolution.md 固定範圍，執行 E/scripts/resolve_diff_scope.py 時加 `--review-only`。顯示範圍並處理 warnings。在執行目錄建立 `detail.md`（只填 E/templates/explain-detail.md 的標題與比較範圍）和 `draft.md`（只填 review-report 標題與待初審狀態列）。不執行解說、分組、畫圖或渲染。

## Phase 2 -- 完成有證據的審查

1. DELEGATE 以 `review` 設定啟動全新 context、能寫檔的 review agent，交付 `agents/review-agent.md` 的絕對路徑、執行目錄、使用者需求／驗收條件原文與審查要求、已知的完整需求或切片說明，以及宿主清單中兩個 Vercel skill 的安裝位置（各項未知就註明），請它唯讀初審，並把結果寫入 `run.json` 的 `artifacts.review_meta` 與 `artifacts.review`。
2. READ 讀取 `rules/review-agent-handoff.md`，依規則驗收兩個結果檔；缺少 subagent 能力、agent 未完成或交接不合格時，揭露原因並停止。
3. WRITE 依已載入規則把審查內容附加到 `detail.md` 並更新 `run.json`，再讀取 `templates/review-report.md`，依骨架與規則在 `draft.md` 疊上初審結果；格式有疑問時才參照 `templates/review-report.example.md`。
4. DELEGATE 僅含圖解時執行 `uv run <run.json 的 tools.render_mermaid> --report <draft.md>` 渲染檢查，依已載入的圖表規則修正到通過。

## Phase 3 -- 雙重複核並交付

1. DELEGATE 呼叫 `/diff-crosscheck`，交付執行目錄、獨立 subagent 的 `crosscheck` 設定與 CLI 的 `codex` 設定（各含模型和推理強度），取得統整後的最終報告；若 `diff-crosscheck` 未安裝，向使用者說明缺少的複核並提示安裝，把草稿狀態列改為「未經獨立複核」後交付。
2. WRITE 只回傳統整後的最終報告與詳細檔路徑。
