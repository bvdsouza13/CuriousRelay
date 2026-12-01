"use client";
import { useState } from "react";
import {
  api,
  jsonBody,
  type Child,
  type components,
} from "@curious-relay/api-client";
import { ArrowRight, BookOpen, Landmark, Plus } from "lucide-react";
import {
  Empty,
  ErrorBox,
  Status,
  humanize,
  useAction,
  useResource,
} from "./ui";

type Statement = {
  amount: string;
  as_of: string;
  note: string;
  source: string;
};
type Account = {
  id: string;
  label: string;
  purpose: "general" | "education";
  currency: string;
  balance_statement: Statement | null;
  statements: Statement[];
  allocated: string;
  unallocated: string | null;
  holdings: { status: string; reason: string };
  returns: { status: string; reason: string };
  share_with_child_id?: string | null;
  child_summary?: string;
  share_balance?: boolean;
};
type FinancialGoal = {
  id: string;
  title: string;
  purpose: "general" | "education";
  currency: string;
  target_amount: string;
  target_date: string;
  allocated: string;
};
type Allocation = {
  id: string;
  title: string;
  account_id: string;
  goal_id: string;
  amount: string;
  currency: string;
};
type Scenario = {
  currency: string;
  full_program_cost: string;
  monthly_required: string | null;
  yearly_required: string | null;
  immediate_shortfall: string | null;
  projected_starting_balance: string;
  months_to_start: number;
  program_years: { year: number; cost: string }[];
  assumptions: Record<string, string | boolean>;
};
type EducationPlan = {
  id: string;
  title: string;
  path: string;
  institution: string;
  source_note: string;
  source_date: string;
  scenario: Scenario;
};
const currencies = [
  "USD",
  "CAD",
  "EUR",
  "GBP",
  "AUD",
  "NZD",
  "CHF",
  "INR",
  "JPY",
];
const today = () => new Date().toISOString().slice(0, 10);
function money(value: string, currency: string) {
  return `${currency} ${value}`;
}

export default function MoneyPlanning({
  currency,
  childrenProfiles,
}: {
  currency: string;
  childrenProfiles: Child[];
}) {
  const accounts = useResource<{ items: Account[] }>(
    "/caregiver/money/accounts",
  );
  const goals = useResource<{ items: FinancialGoal[] }>(
    "/caregiver/money/goals",
  );
  const allocations = useResource<{ items: Allocation[] }>(
    "/caregiver/money/allocations",
  );
  const plans = useResource<{ items: EducationPlan[] }>(
    "/caregiver/money/education-plans",
  );
  const [view, setView] = useState<"accounts" | "education">("accounts");
  const [accountForm, setAccountForm] = useState(false);
  const [goalForm, setGoalForm] = useState(false);
  const [editAccount, setEditAccount] = useState<Account | null>(null);
  const [message, setMessage] = useState("");
  const action = useAction();
  const refresh = () => {
    accounts.refresh();
    goals.refresh();
    allocations.refresh();
    plans.refresh();
  };
  return (
    <section className="stack">
      <div className="row spread">
        <div>
          <p className="eyebrow">Caregiver planning</p>
          <h2>Give each goal a place.</h2>
        </div>
        <div className="tabs" style={{ margin: 0 }}>
          <button
            className={`tab ${view === "accounts" ? "active" : ""}`}
            onClick={() => setView("accounts")}
          >
            Accounts & goals
          </button>
          <button
            className={`tab ${view === "education" ? "active" : ""}`}
            onClick={() => setView("education")}
          >
            Education paths
          </button>
        </div>
      </div>
      <ErrorBox
        message={
          accounts.error ||
          goals.error ||
          allocations.error ||
          plans.error ||
          action.error
        }
      />
      {message && <Status>{message}</Status>}
      {view === "accounts" ? (
        <>
          <div className="notice info">
            Keep general savings and education-designated assets separate.
            Balances below are dated caregiver-verified statements, not live
            account feeds. Allocations are plans; no money is moved.
          </div>
          <div className="row">
            <button
              className="btn secondary"
              onClick={() => {
                setEditAccount(null);
                setAccountForm((v) => !v);
              }}
            >
              <Plus size={17} />
              Add an account
            </button>
            <button
              className="btn secondary"
              onClick={() => setGoalForm((v) => !v)}
            >
              <Plus size={17} />
              Add a financial goal
            </button>
          </div>
          {accountForm && (
            <AccountForm
              key={editAccount?.id || "new"}
              currency={currency}
              childrenProfiles={childrenProfiles}
              account={editAccount}
              onDone={() => {
                setAccountForm(false);
                setEditAccount(null);
                setMessage(
                  "Account details saved. Dated source statements are retained.",
                );
                refresh();
              }}
            />
          )}
          {goalForm && (
            <FinancialGoalForm
              currency={currency}
              childrenProfiles={childrenProfiles}
              onDone={() => {
                setGoalForm(false);
                setMessage("Financial goal saved.");
                refresh();
              }}
            />
          )}
          {accounts.data?.items.length ? (
            <div className="grid-two">
              {accounts.data.items.map((account) => (
                <article className="panel stack" key={account.id}>
                  <div className="row spread">
                    <Landmark size={24} />
                    <span className="pill">
                      {account.purpose === "education"
                        ? "Education-designated"
                        : "General savings"}
                    </span>
                  </div>
                  <h3>{account.label}</h3>
                  {account.balance_statement ? (
                    <>
                      <p>
                        <strong style={{ fontSize: "1.5rem" }}>
                          {money(
                            account.balance_statement.amount,
                            account.currency,
                          )}
                        </strong>
                        <br />
                        <small>
                          Caregiver-verified balance · as of{" "}
                          {account.balance_statement.as_of}
                        </small>
                      </p>
                      <p className="muted">
                        {money(account.allocated, account.currency)} allocated
                        <br />
                        {money(
                          account.unallocated || "0",
                          account.currency,
                        )}{" "}
                        unallocated from this statement
                      </p>
                    </>
                  ) : (
                    <p className="muted">
                      Balance unavailable. Add a dated verified statement before
                      allocating assets.
                    </p>
                  )}
                  <small>
                    Current holdings and investment returns: unavailable.
                    Transactions alone do not establish them.
                  </small>
                  <button
                    className="btn secondary"
                    onClick={() => {
                      setEditAccount(account);
                      setAccountForm(true);
                    }}
                  >
                    Update statement or sharing
                  </button>
                  <details>
                    <summary>
                      Statement history ({account.statements.length})
                    </summary>
                    {account.statements.map((statement, index) => (
                      <div
                        className="subtle-card"
                        key={index}
                        style={{ marginTop: 10 }}
                      >
                        <p>
                          {money(statement.amount, account.currency)} ·{" "}
                          {statement.as_of}
                        </p>
                        <small>{statement.note} · Caregiver verified</small>
                      </div>
                    ))}
                  </details>
                </article>
              ))}
            </div>
          ) : (
            <Empty title="Start with a dated source">
              Add an account you want to plan with. A label alone does not
              create a balance.
            </Empty>
          )}
          <section className="panel stack">
            <h3>Financial goals and allocations</h3>
            {goals.data?.items.length ? (
              goals.data.items.map((goal) => (
                <div className="subtle-card" key={goal.id}>
                  <div className="row spread">
                    <strong>{goal.title}</strong>
                    <span className="pill">{humanize(goal.purpose)}</span>
                  </div>
                  <p>
                    {money(goal.allocated, goal.currency)} allocated toward{" "}
                    {money(goal.target_amount, goal.currency)} · target{" "}
                    {goal.target_date}
                  </p>
                </div>
              ))
            ) : (
              <p className="muted">
                Add a general or education goal to plan how existing assets will
                be used.
              </p>
            )}
            {!!accounts.data?.items.length && !!goals.data?.items.length && (
              <form
                className="stack"
                onSubmit={async (event) => {
                  event.preventDefault();
                  const data = new FormData(event.currentTarget);
                  const value = await action.run(() =>
                    api("/caregiver/money/allocations", {
                      method: "POST",
                      body: jsonBody("FinancialAllocationInput", {
                        account_id: String(data.get("account_id")),
                        goal_id: String(data.get("goal_id")),
                        amount: String(data.get("amount")),
                      }),
                    }),
                  );
                  if (value) {
                    setMessage("Allocation saved. No money was transferred.");
                    refresh();
                  }
                }}
              >
                <div className="grid-three">
                  <div className="field">
                    <label htmlFor="allocate-account">From account</label>
                    <select id="allocate-account" name="account_id" required>
                      {accounts.data.items.map((account) => (
                        <option key={account.id} value={account.id}>
                          {account.label} · {account.currency}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="field">
                    <label htmlFor="allocate-goal">Toward goal</label>
                    <select id="allocate-goal" name="goal_id" required>
                      {goals.data.items.map((goal) => (
                        <option key={goal.id} value={goal.id}>
                          {goal.title} · {goal.currency}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="field">
                    <label htmlFor="allocate-amount">
                      Total allocated to this goal
                    </label>
                    <input
                      id="allocate-amount"
                      name="amount"
                      inputMode="decimal"
                      required
                      placeholder="0.00"
                    />
                    <small>
                      Replaces this account/goal allocation. Enter 0 to release
                      it.
                    </small>
                  </div>
                </div>
                <div>
                  <button className="btn secondary" disabled={action.busy}>
                    Set allocation
                    <ArrowRight size={17} />
                  </button>
                </div>
              </form>
            )}
            {allocations.data?.items.map((item) => (
              <p key={item.id} className="muted">
                {item.title}: {money(item.amount, item.currency)}
              </p>
            ))}
          </section>
        </>
      ) : (
        <>
          <EducationForm
            currency={currency}
            childrenProfiles={childrenProfiles}
            onSaved={() => {
              setMessage("Education plan saved with its dated assumptions.");
              plans.refresh();
            }}
          />
          {plans.data?.items.map((plan) => (
            <article className="panel stack" key={plan.id}>
              <span className="pill">
                <BookOpen size={14} />
                {plan.path}
              </span>
              <h3>{plan.title}</h3>
              <p className="muted">
                {plan.institution} · estimate dated {plan.source_date}
              </p>
              <p>{plan.source_note}</p>
              <ScenarioView scenario={plan.scenario} />
            </article>
          ))}
        </>
      )}
    </section>
  );
}

function AccountForm({
  currency,
  childrenProfiles,
  account,
  onDone,
}: {
  currency: string;
  childrenProfiles: Child[];
  account: Account | null;
  onDone: () => void;
}) {
  const [includeStatement, setIncludeStatement] = useState(false);
  const [share, setShare] = useState(!!account?.share_with_child_id);
  const action = useAction();
  return (
    <form
      className="panel stack"
      onSubmit={async (event) => {
        event.preventDefault();
        const data = new FormData(event.currentTarget);
        const statement = includeStatement
          ? {
              amount: String(data.get("amount")),
              as_of: String(data.get("as_of")),
              note: String(data.get("note")),
            }
          : null;
        const common = {
          label: String(data.get("label")),
          ...(statement ? { statement } : {}),
          share_with_child_id: share ? String(data.get("share_child")) : null,
          child_summary: share ? String(data.get("child_summary")) : "",
          share_balance: share && data.get("share_balance") === "on",
        };
        const result = await action.run(() =>
          api(
            account
              ? `/caregiver/money/accounts/${account.id}`
              : "/caregiver/money/accounts",
            {
              method: account ? "PATCH" : "POST",
              body: account
                ? jsonBody("FinancialAccountPatch", common)
                : jsonBody("FinancialAccountInput", {
                    ...common,
                    purpose: String(data.get("purpose")) as
                      | "general"
                      | "education",
                    currency: String(data.get("currency")),
                  }),
            },
          ),
        );
        if (result) onDone();
      }}
    >
      <h3>{account ? `Update ${account.label}` : "Add a planning account"}</h3>
      <ErrorBox message={action.error} />
      <div className="grid-three">
        <div className="field">
          <label htmlFor="account-label">Account label</label>
          <input
            id="account-label"
            name="label"
            defaultValue={account?.label || ""}
            required
            maxLength={200}
            placeholder="A name, not an account number"
          />
        </div>
        <div className="field">
          <label htmlFor="account-purpose">Asset purpose</label>
          <select
            id="account-purpose"
            name="purpose"
            defaultValue={account?.purpose || "general"}
            disabled={!!account}
          >
            <option value="general">General savings</option>
            <option value="education">Education-designated</option>
          </select>
        </div>
        <div className="field">
          <label htmlFor="account-currency">Account currency</label>
          <select
            id="account-currency"
            name="currency"
            defaultValue={account?.currency || currency}
            disabled={!!account}
          >
            {currencies.map((value) => (
              <option key={value}>{value}</option>
            ))}
          </select>
        </div>
      </div>
      <label className="checkbox">
        <input
          type="checkbox"
          checked={includeStatement}
          onChange={(e) => setIncludeStatement(e.target.checked)}
        />
        Add a balance I have verified from a dated statement
      </label>
      {includeStatement && (
        <div className="grid-three">
          <div className="field">
            <label htmlFor="statement-amount">Verified balance</label>
            <input
              id="statement-amount"
              name="amount"
              inputMode="decimal"
              required
            />
          </div>
          <div className="field">
            <label htmlFor="statement-date">Statement as-of date</label>
            <input
              id="statement-date"
              name="as_of"
              type="date"
              max={today()}
              required
            />
          </div>
          <div className="field">
            <label htmlFor="statement-note">Source note</label>
            <input
              id="statement-note"
              name="note"
              minLength={5}
              required
              placeholder="For example, November statement reviewed"
            />
          </div>
        </div>
      )}
      <div className="subtle-card stack">
        <label className="checkbox">
          <input
            type="checkbox"
            checked={share}
            disabled={!childrenProfiles.length}
            onChange={(e) => setShare(e.target.checked)}
          />
          Share an approved summary with one child
        </label>
        {share && (
          <>
            <div className="field">
              <label htmlFor="account-share-child">
                Child allowed to see this summary
              </label>
              <select
                id="account-share-child"
                name="share_child"
                defaultValue={
                  account?.share_with_child_id || childrenProfiles[0]?.id
                }
                required
              >
                {childrenProfiles.map((child) => (
                  <option key={child.id} value={child.id}>
                    {child.display_name}
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="account-child-summary">
                Approved child-facing summary
              </label>
              <textarea
                id="account-child-summary"
                name="child_summary"
                defaultValue={account?.child_summary || ""}
                maxLength={1000}
              />
            </div>
            <label className="checkbox">
              <input
                name="share_balance"
                type="checkbox"
                defaultChecked={account?.share_balance || false}
              />
              Also share the dated verified balance
            </label>
            <small>
              The child’s money module must also be enabled. Statement notes,
              history, and financial reports remain in caregiver views.
            </small>
          </>
        )}
      </div>
      <div>
        <button className="btn" disabled={action.busy}>
          {account ? "Save account update" : "Save account"}
        </button>
      </div>
    </form>
  );
}

function FinancialGoalForm({
  currency,
  childrenProfiles,
  onDone,
}: {
  currency: string;
  childrenProfiles: Child[];
  onDone: () => void;
}) {
  const action = useAction();
  return (
    <form
      className="panel stack"
      onSubmit={async (event) => {
        event.preventDefault();
        const data = new FormData(event.currentTarget);
        const result = await action.run(() =>
          api("/caregiver/money/goals", {
            method: "POST",
            body: jsonBody("FinancialGoalInput", {
              title: String(data.get("title")),
              purpose: String(data.get("purpose")) as "general" | "education",
              currency: String(data.get("currency")),
              target_amount: String(data.get("amount")),
              target_date: String(data.get("date")),
              child_id: String(data.get("child_id")) || null,
            }),
          }),
        );
        if (result) onDone();
      }}
    >
      <h3>Add a financial goal</h3>
      <ErrorBox message={action.error} />
      <div className="grid-three">
        <div className="field">
          <label htmlFor="financial-goal-title">Goal title</label>
          <input id="financial-goal-title" name="title" required />
        </div>
        <div className="field">
          <label htmlFor="financial-goal-purpose">Goal purpose</label>
          <select id="financial-goal-purpose" name="purpose">
            <option value="general">General savings</option>
            <option value="education">Education</option>
          </select>
        </div>
        <div className="field">
          <label htmlFor="financial-goal-currency">Goal currency</label>
          <select
            id="financial-goal-currency"
            name="currency"
            defaultValue={currency}
          >
            {currencies.map((value) => (
              <option key={value}>{value}</option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="financial-goal-amount">Target amount</label>
          <input
            id="financial-goal-amount"
            name="amount"
            inputMode="decimal"
            required
          />
        </div>
        <div className="field">
          <label htmlFor="financial-goal-date">Target date</label>
          <input id="financial-goal-date" name="date" type="date" required />
        </div>
        <div className="field">
          <label htmlFor="financial-goal-child">Planning for</label>
          <select id="financial-goal-child" name="child_id">
            <option value="">Household</option>
            {childrenProfiles.map((child) => (
              <option key={child.id} value={child.id}>
                {child.display_name}
              </option>
            ))}
          </select>
        </div>
      </div>
      <div>
        <button className="btn" disabled={action.busy}>
          Save financial goal
        </button>
      </div>
    </form>
  );
}

function ScenarioView({ scenario }: { scenario: Scenario }) {
  return (
    <div className="stack">
      <div className="grid-three">
        <div className="subtle-card">
          <small>Full program cost at future prices</small>
          <h3>{money(scenario.full_program_cost, scenario.currency)}</h3>
        </div>
        <div className="subtle-card">
          <small>Required monthly contribution</small>
          <h3>
            {scenario.monthly_required === null
              ? "No saving months remain"
              : money(scenario.monthly_required, scenario.currency)}
          </h3>
        </div>
        <div className="subtle-card">
          <small>Yearly equivalent</small>
          <h3>
            {scenario.yearly_required === null
              ? "Not applicable"
              : money(scenario.yearly_required, scenario.currency)}
          </h3>
        </div>
      </div>
      {scenario.immediate_shortfall && (
        <p>
          Immediate shortfall:{" "}
          {money(scenario.immediate_shortfall, scenario.currency)}
        </p>
      )}
      <div className="row">
        {scenario.program_years.map((year) => (
          <span className="pill" key={year.year}>
            Year {year.year}: {money(year.cost, scenario.currency)}
          </span>
        ))}
      </div>
      <p className="muted">
        {scenario.months_to_start} whole saving months. Contributions occur at
        the{" "}
        {scenario.assumptions.contribution_timing === "start_of_month"
          ? "start"
          : "end"}{" "}
        of each month. The scenario funds the full program by its start and
        assumes no investment growth during study. Rates are assumptions, not
        guarantees; taxes, fees, and grants are excluded.
      </p>
      <details>
        <summary>All dated assumptions</summary>
        <dl>
          {Object.entries(scenario.assumptions).map(([key, value]) => (
            <div key={key} className="row spread">
              <dt>{humanize(key)}</dt>
              <dd>{String(value)}</dd>
            </div>
          ))}
        </dl>
      </details>
    </div>
  );
}
function EducationForm({
  currency,
  childrenProfiles,
  onSaved,
}: {
  currency: string;
  childrenProfiles: Child[];
  onSaved: () => void;
}) {
  const action = useAction();
  const [scenario, setScenario] = useState<Scenario | null>(null);
  const [ready, setReady] = useState<
    components["schemas"]["EducationPlanInput"] | null
  >(null);
  return (
    <form
      className="panel stack"
      onChange={() => {
        setReady(null);
        setScenario(null);
      }}
      onSubmit={async (event) => {
        event.preventDefault();
        const data = new FormData(event.currentTarget);
        const plan: components["schemas"]["EducationPlanInput"] = {
          title: String(data.get("title")),
          path: String(data.get("path")),
          institution: String(data.get("institution")),
          region: String(data.get("region")),
          source_note: String(data.get("source_note")),
          child_id: String(data.get("child_id")) || null,
          annual_cost: String(data.get("annual_cost")),
          currency: String(data.get("currency")),
          program_years: Number(data.get("program_years")),
          expected_start_date: String(data.get("expected_start_date")),
          source_date: String(data.get("source_date")),
          annual_growth: String(data.get("annual_growth")),
          annual_inflation: String(data.get("annual_inflation")),
          starting_balance: String(data.get("starting_balance")),
          contribution_timing: String(data.get("contribution_timing")) as
            | "start_of_month"
            | "end_of_month",
        };
        const value = await action.run(() =>
          api<Scenario>("/caregiver/money/education-projection", {
            method: "POST",
            body: jsonBody("EducationProjectionInput", {
              annual_cost: plan.annual_cost,
              currency: plan.currency,
              program_years: plan.program_years,
              expected_start_date: plan.expected_start_date,
              source_date: plan.source_date,
              annual_growth: plan.annual_growth,
              annual_inflation: plan.annual_inflation,
              starting_balance: plan.starting_balance,
              contribution_timing: plan.contribution_timing,
            }),
          }),
        );
        if (value) {
          setScenario(value);
          setReady(plan);
        }
      }}
    >
      <h3>Explore an education path</h3>
      <p className="muted">
        University, community college, vocational training, or another chosen
        path. These costs are your dated estimates; no official cost source is
        claimed. Education or college sports do not guarantee a professional
        career.
      </p>
      <ErrorBox message={action.error} />
      <div className="grid-three">
        <div className="field">
          <label htmlFor="education-title">Plan title</label>
          <input id="education-title" name="title" required />
        </div>
        <div className="field">
          <label htmlFor="education-path">Education path</label>
          <select id="education-path" name="path">
            <option>University</option>
            <option>Community college</option>
            <option>Vocational training</option>
            <option>Other caregiver-selected path</option>
          </select>
        </div>
        <div className="field">
          <label htmlFor="education-institution">Institution or provider</label>
          <input
            id="education-institution"
            name="institution"
            defaultValue="Not chosen"
            required
          />
        </div>
        <div className="field">
          <label htmlFor="education-region">Region</label>
          <input id="education-region" name="region" required />
        </div>
        <div className="field">
          <label htmlFor="education-child">Planning for</label>
          <select id="education-child" name="child_id">
            <option value="">Household</option>
            {childrenProfiles.map((child) => (
              <option key={child.id} value={child.id}>
                {child.display_name}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="education-currency">Planning currency</label>
          <select
            id="education-currency"
            name="currency"
            defaultValue={currency}
          >
            {currencies.map((value) => (
              <option key={value}>{value}</option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="education-cost">Annual full cost estimate</label>
          <input
            id="education-cost"
            name="annual_cost"
            inputMode="decimal"
            required
          />
          <small>
            Include the costs you intend to fund; state exclusions in the source
            note.
          </small>
        </div>
        <div className="field">
          <label htmlFor="education-source-date">
            Cost estimate as-of date
          </label>
          <input
            id="education-source-date"
            name="source_date"
            type="date"
            max={today()}
            required
          />
        </div>
        <div className="field">
          <label htmlFor="education-start">Expected start date</label>
          <input
            id="education-start"
            name="expected_start_date"
            type="date"
            min={today()}
            required
          />
        </div>
        <div className="field">
          <label htmlFor="education-years">Program years</label>
          <input
            id="education-years"
            name="program_years"
            type="number"
            min="1"
            max="12"
            defaultValue="4"
            required
          />
        </div>
        <div className="field">
          <label htmlFor="education-inflation">
            Annual cost inflation (decimal)
          </label>
          <input
            id="education-inflation"
            name="annual_inflation"
            defaultValue="0.03"
            inputMode="decimal"
            required
          />
        </div>
        <div className="field">
          <label htmlFor="education-growth">
            Annual savings growth (decimal)
          </label>
          <input
            id="education-growth"
            name="annual_growth"
            defaultValue="0"
            inputMode="decimal"
            required
          />
        </div>
        <div className="field">
          <label htmlFor="education-balance">Scenario starting balance</label>
          <input
            id="education-balance"
            name="starting_balance"
            defaultValue="0"
            inputMode="decimal"
            required
          />
          <small>
            A scenario input; it does not change account balances or
            allocations.
          </small>
        </div>
        <div className="field">
          <label htmlFor="education-timing">Monthly contribution timing</label>
          <select id="education-timing" name="contribution_timing">
            <option value="end_of_month">End of month</option>
            <option value="start_of_month">Start of month</option>
          </select>
        </div>
      </div>
      <div className="field">
        <label htmlFor="education-source-note">
          Source, included costs, and missing information
        </label>
        <textarea
          id="education-source-note"
          name="source_note"
          minLength={5}
          maxLength={2000}
          required
          placeholder="Where this estimate came from, when you checked it, and what it includes or leaves out."
        />
      </div>
      <div className="row">
        <button className="btn secondary" disabled={action.busy}>
          Preview education scenario
        </button>
        {ready && (
          <button
            type="button"
            className="btn"
            disabled={action.busy}
            onClick={async () => {
              const value = await action.run(() =>
                api("/caregiver/money/education-plans", {
                  method: "POST",
                  body: jsonBody("EducationPlanInput", ready),
                }),
              );
              if (value) {
                setReady(null);
                onSaved();
              }
            }}
          >
            Save this reviewed plan
          </button>
        )}
      </div>
      {scenario && <ScenarioView scenario={scenario} />}
    </form>
  );
}
