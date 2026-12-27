export type Fields = Record<string, string | null>;
export type Issue = {
  code: string;
  severity: string;
  message: string;
  facts: Record<string, unknown>;
};
export type Invoice = {
  id: string;
  name: string;
  status: string;
  phase: string;
  fields: Fields;
  lines: Fields[];
  evidence: Record<
    string,
    {
      page: number;
      value: string;
      source: string;
      state: string;
      box?: number[];
    }
  >;
  checks: Issue[];
  history: {
    action: string;
    created: string;
    actor: string;
    label: string;
    old_value: unknown;
    new_value: unknown;
    reason: string;
  }[];
  version: number;
  created: string;
  failure: string;
  pages: number;
  detail: {
    suggestions?: string[];
    comparison?: Record<string, string>[];
    corrected?: string[];
    finance_review?: boolean;
    finance_approved?: boolean;
    embedded_ubl?: { fields: Fields; lines: Fields[]; warnings: string[]; visual_conflicts: string[] };
  };
  overrides: Record<string, string>;
  approvals: { actor: string }[];
  uploader: string;
};
export type User = {
  org: string;
  role: string;
  label: string;
  actor: string;
  demo: boolean;
};
