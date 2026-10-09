import { useState } from "react";
import Badge from "../components/Badge";
import { statusLabel } from "../labels";
import type { MailAccountStatus, SavedMailAccount } from "../types";

export interface ConnectionFeedback {
  state: "testing" | "success" | "error";
  message: string;
}

interface AccountPanelProps {
  account: MailAccountStatus;
  busy: boolean;
  connectionFeedback?: ConnectionFeedback | null;
  onBind: (provider: "qq" | "163" | "126" | "yeah", email: string, code: string) => Promise<void>;
  onActivate: (accountId: string) => Promise<void>;
  onTest: () => Promise<void>;
  onSync: () => Promise<void>;
  onUnbind: () => Promise<void>;
}

function AccountDetails({ account }: { account: MailAccountStatus }) {
  const lastSynced = account.sync?.last_synced_at
    ? new Date(account.sync.last_synced_at).toLocaleString("zh-CN", { hour12: false })
    : "尚未同步";
  return (
    <div className="account-details">
      <div>
        <span>同步状态</span>
        <strong title={account.sync?.status}>
          {statusLabel(account.sync?.status ?? "idle")}
        </strong>
      </div>
      <div><span>草稿模型</span><strong>{account.model === "deepseek" ? "DeepSeek" : "MockModel"}</strong></div>
      <div><span>上次同步</span><strong>{lastSynced}</strong></div>
    </div>
  );
}

function ConnectedAccount({
  account,
  busy,
  connectionFeedback,
  onBind,
  onActivate,
  onTest,
  onSync,
  onUnbind,
}: AccountPanelProps) {
  const [showSwitch, setShowSwitch] = useState(false);
  return (
    <>
    <section className="panel account-panel">
      <div className="section-heading">
        <div><h2>{account.provider === "163" || account.provider === "126" || account.provider === "yeah" ? "网易邮箱已连接" : "QQ 邮箱已连接"}</h2><p>{account.email_address}</p></div>
        <Badge
          tone={account.status === "error" ? "danger" : "success"}
          title={account.status}
        >
          {statusLabel(account.status ?? "connected")}
        </Badge>
      </div>
      <AccountDetails account={account} />
      {account.last_error && <div className="alert">{account.last_error}</div>}
      {connectionFeedback && (
        <div
          className={`connection-feedback connection-feedback-${connectionFeedback.state}`}
          role="status"
        >
          {connectionFeedback.message}
        </div>
      )}
      <p className="security-note">
        邮箱授权凭据已加密保存在本机。连接测试只验证 IMAP/SMTP 登录与 NOOP，不会发送邮件。
      </p>
      <div className="actions">
        <button className="secondary" disabled={busy} onClick={() => setShowSwitch((open) => !open)}>
          {showSwitch ? "收起切换" : "切换邮箱"}
        </button>
        <button className="secondary danger" disabled={busy} onClick={() => void onUnbind()}>
          解绑并删除凭据
        </button>
        <button className="secondary" disabled={busy} onClick={() => void onTest()}>
          {connectionFeedback?.state === "testing" ? "正在测试…" : "测试连接"}
        </button>
        <button className="primary" disabled={busy} onClick={() => void onSync()}>
          {busy && connectionFeedback?.state !== "testing" ? "同步中…" : "同步未读邮件"}
        </button>
      </div>
    </section>
    {showSwitch && <BindAccount busy={busy} onBind={onBind} savedAccounts={account.saved_accounts ?? []} onActivate={onActivate} />}
    </>
  );
}

function BindAccount({ busy, onBind, savedAccounts, onActivate }: Pick<AccountPanelProps, "busy" | "onBind" | "onActivate"> & { savedAccounts: SavedMailAccount[] }) {
  const [provider, setProvider] = useState<"qq" | "163" | "126" | "yeah">("qq");
  const [email, setEmail] = useState("");
  const [authorizationCode, setAuthorizationCode] = useState("");

  async function bind() {
    await onBind(provider, email, authorizationCode);
    setAuthorizationCode("");
  }



  return (
    <section className="panel account-panel">
      <div className="section-heading">
        <div><h2>连接邮箱</h2><p>支持 QQ 邮箱和网易邮箱。授权码会加密保存在本机。</p></div>
      </div>
      {savedAccounts.length > 0 && <div className="saved-mail-accounts"><strong>已保存的邮箱</strong>{savedAccounts.map((saved) => <div className="saved-mail-account" key={saved.account_id}><span>{saved.provider === "qq" ? "QQ 邮箱" : "网易邮箱"} · {saved.email_address}</span>{saved.is_active ? <span className="saved-mail-active">当前使用</span> : <button className="secondary" disabled={busy} onClick={() => void onActivate(saved.account_id)}>切换到此邮箱</button>}</div>)}</div>}
      <label>邮箱服务商
        <select value={provider} onChange={(event) => setProvider(event.target.value as typeof provider)}>
          <option value="qq">QQ 邮箱 / Foxmail</option>
          <option value="163">网易 163 邮箱</option>
          <option value="126">网易 126 邮箱</option>
          <option value="yeah">网易 yeah.net 邮箱</option>
        </select>
      </label>
      <label>邮箱地址
        <input type="email" value={email} onChange={(event) => setEmail(event.target.value)} placeholder={provider === "qq" ? "example@qq.com" : provider === "163" ? "example@163.com" : provider === "126" ? "example@126.com" : "example@yeah.net"} autoComplete="email" />
      </label>
      <label>客户端授权码
        <input type="password" value={authorizationCode} onChange={(event) => setAuthorizationCode(event.target.value)} placeholder="不是邮箱登录密码" autoComplete="new-password" />
      </label>
      <p className="security-note">先在邮箱设置中开启 IMAP/SMTP 并生成客户端授权码。验证只进行 IMAP/SMTP 登录检查，不会发送邮件；授权码会加密保存在本机。</p>
      <button className="primary wide" disabled={busy || !email || !authorizationCode} onClick={() => void bind()}>{busy ? "正在验证连接…" : "验证并绑定邮箱"}</button>

    </section>
  );
}

export default function AccountPanel(props: AccountPanelProps) {
  return props.account.connected
    ? <ConnectedAccount {...props} />
    : <BindAccount busy={props.busy} onBind={props.onBind} savedAccounts={props.account.saved_accounts ?? []} onActivate={props.onActivate} />;
}
