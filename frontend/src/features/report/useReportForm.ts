import { useState, useEffect } from "react";

import { apiClient } from "../../lib/apiClient";
import { useResource } from "../../lib/useResource";
import type {
  Mood,
  ReportDraftItem,
  ReportDraftListResponse,
  ReportHistoryPage,
  ReportRequest,
  ReportResponse,
  ReportStatus,
} from "../../lib/types";
import { clearAutosave, readAutosave, writeAutosave, type ReportAutosave } from "./reportAutosave";

const today = () => new Date().toISOString().slice(0, 10);

const FEEDBACK_AUTO_HIDE_MS = 5000;
const HISTORY_PATH = "/api/report/history/page";

export interface ReportFormFeedback {
  severity: "success" | "error";
  message: string;
}

export function useReportForm(userId: number) {
  const [keep, setKeep] = useState("");
  const [problem, setProblem] = useState("");
  const [tryText, setTryText] = useState("");
  const [mood, setMood] = useState<Mood[]>([]);
  const [moodComment, setMoodComment] = useState("");
  const [feedback, setFeedback] = useState<ReportFormFeedback | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [historyCursors, setHistoryCursors] = useState<(number | null)[]>([null]);
  const beforeId = historyCursors[historyCursors.length - 1];
  const historyPath = beforeId === null ? HISTORY_PATH : `${HISTORY_PATH}?beforeId=${beforeId}`;
  const { data: historyPage, error: historyError, reload: reloadHistory } =
    useResource<ReportHistoryPage>(historyPath);
  const [drafts, setDrafts] = useState<ReportDraftItem[]>([]);
  const [draftDate, setDraftDate] = useState<string | null>(null);
  const [pendingRestore, setPendingRestore] = useState<ReportAutosave | null>(() =>
    readAutosave(userId),
  );
  // ユーザーが編集を始めてから自動保存する。初期表示の空フォームで前回の入力内容を上書きしないため
  const [autosaveEnabled, setAutosaveEnabled] = useState(false);

  const showOlderHistory = () => {
    if (historyPage?.nextBeforeId != null) {
      setHistoryCursors([...historyCursors, historyPage.nextBeforeId]);
    }
  };

  const showNewerHistory = () => setHistoryCursors((cursors) => cursors.slice(0, -1));

  const fetchDrafts = async () => {
    const data = await apiClient.get<ReportDraftListResponse>("/api/report/drafts");
    setDrafts(data.drafts);
  };

  useEffect(() => {
    if (!autosaveEnabled || pendingRestore) return;
    writeAutosave({ keep, problem, try: tryText, mood, moodComment, draftDate }, userId);
  }, [autosaveEnabled, pendingRestore, keep, problem, tryText, mood, moodComment, draftDate, userId]);

  useEffect(() => {
    if (!feedback) return;
    const timer = setTimeout(() => setFeedback(null), FEEDBACK_AUTO_HIDE_MS);
    return () => clearTimeout(timer);
  }, [feedback]);

  const withAutosave =
    <T,>(setter: (value: T) => void) =>
    (value: T) => {
      setter(value);
      setAutosaveEnabled(true);
    };

  // 提出や「新規作成に戻す」で編集が完了した入力内容は、再読み込み時に復元候補として出さない。
  // ただし復元確認中は、利用者が選ぶ前の再読み込みで前回の入力を失わないよう消去しない(docs/screens/report.md参照)
  const finishEditing = () => {
    setAutosaveEnabled(false);
    if (!pendingRestore) clearAutosave(userId);
  };

  const restoreAutosave = () => {
    if (!pendingRestore) return;
    setKeep(pendingRestore.keep);
    setProblem(pendingRestore.problem);
    setTryText(pendingRestore.try);
    setMood(pendingRestore.mood);
    setMoodComment(pendingRestore.moodComment);
    setDraftDate(pendingRestore.draftDate);
    setFeedback(null);
    setPendingRestore(null);
    setAutosaveEnabled(true);
  };

  const discardAutosave = () => {
    clearAutosave(userId);
    setPendingRestore(null);
  };

  const loadDraft = (item: ReportDraftItem) => {
    setKeep(item.keep);
    setProblem(item.problem);
    setTryText(item.try);
    setMood(item.mood);
    setMoodComment(item.moodComment);
    setDraftDate(item.date);
    setFeedback(null);
    setAutosaveEnabled(true);
  };

  const clearDraft = () => {
    setKeep("");
    setProblem("");
    setTryText("");
    setMood([]);
    setMoodComment("");
    setDraftDate(null);
    setFeedback(null);
    finishEditing();
  };

  const deleteDraft = async (id: number) => {
    try {
      await apiClient.del(`/api/report/drafts/${id}`);
      setDrafts((prev) => prev.filter((draft) => draft.id !== id));
    } catch {
      setFeedback({ severity: "error", message: "下書きの削除に失敗しました。時間をおいて再度お試しください。" });
    }
  };

  const submit = async (status: ReportStatus) => {
    setSubmitting(true);
    try {
      const payload: ReportRequest = {
        date: draftDate ?? today(),
        keep,
        problem,
        try: tryText,
        mood,
        moodComment,
        status,
      };
      // !NOTE: タブの認証が更新されても、書きかけの本文の所有者は作成時の利用者のまま。
      const result = await apiClient.post<ReportResponse>("/api/report", payload, userId);
      setFeedback({
        severity: "success",
        message: status === "submitted" ? `提出しました！（${result.id}）` : "下書きを保存しました。",
      });
      if (status === "submitted") {
        // !NOTE: 履歴の取得に失敗しても、保存済みの提出を失敗として扱わない。
        if (beforeId === null) void reloadHistory();
        else setHistoryCursors([null]);
        setDraftDate(null);
        finishEditing();
      } else {
        await fetchDrafts();
      }
      return result;
    } catch {
      setFeedback({
        severity: "error",
        message:
          status === "submitted"
            ? "提出に失敗しました。時間をおいて再度お試しください。"
            : "下書きの保存に失敗しました。時間をおいて再度お試しください。",
      });
      return null;
    } finally {
      setSubmitting(false);
    }
  };

  return {
    keep,
    setKeep: withAutosave(setKeep),
    problem,
    setProblem: withAutosave(setProblem),
    tryText,
    setTryText: withAutosave(setTryText),
    mood,
    setMood: withAutosave(setMood),
    moodComment,
    setMoodComment: withAutosave(setMoodComment),
    feedback,
    setFeedback,
    submitting,
    submit,
    historyPage,
    historyError,
    historyPageNumber: historyCursors.length,
    showOlderHistory,
    showNewerHistory,
    reloadHistory,
    drafts,
    draftDate,
    fetchDrafts,
    loadDraft,
    clearDraft,
    deleteDraft,
    pendingRestore,
    restoreAutosave,
    discardAutosave,
  };
}
