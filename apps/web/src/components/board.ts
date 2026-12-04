import type { CSSProperties } from "react";

/** Shared look for every react-chessboard: the lab palette from index.css. */
export const boardTheme = {
  customDarkSquareStyle: { backgroundColor: "var(--color-board-dark)" },
  customLightSquareStyle: { backgroundColor: "var(--color-board-light)" },
  customBoardStyle: { borderRadius: "6px", boxShadow: "0 12px 40px rgb(0 0 0 / 0.45)" } as Record<string, string | number>,
};

export const LAST_MOVE_FROM: CSSProperties = { background: "rgb(211 175 139 / 0.45)" };
export const LAST_MOVE_TO: CSSProperties = { background: "rgb(211 175 139 / 0.65)" };
export const SELECTED: CSSProperties = { boxShadow: "inset 0 0 0 4px rgb(143 180 137)" };
