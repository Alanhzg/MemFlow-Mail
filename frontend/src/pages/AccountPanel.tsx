import { useState } from "react";
import type { MailAccountStatus } from "../types";
import Badge from "../components/Badge";

export default function AccountPanel({ account, busy, onBind, onSync, onUnbind }: { account: MailAccountStatus; busy: boolean; onBind: (email: string, code: string) => Promise<void>; onSync: () => Promise<void>; onUnbind: () => Promise<void> }) {
  const [email, setEmail] = useState("");
  const [authorizationCode, setAuthorizationCode] = useState("");

  if (account.connected) {
    return <section className="panel account-panel"><div className="section-heading"><div><h2>QQ 邮箱已连接</h2><p>{account.email_address}</p></div><Badge tone={account.status === "error" ? "danger" : "success"}>{account.status ?? "connected"}</Badge></div><div className="account-details"><div><span>同步状态</span><strong>{account.sync?.status ?? "idle"}</strong></div><div><span>草稿模型</span><strong>{account.model === "deepseek" ? "DeepSeek" : "MockModel"}</strong></div><div><span>上次同步</span><strong>{account.sync?.last_synced_at ?? "—"}</strong></div></div>{account.last_error && <div className="alert">{account.last_error}</div>}<p className="security-note">授权码已加密保存在本机。连接测试不会发送邮件；真实回复只有在审批中心批准后才会发送。</p><div className="actions"><button className="secondary danger" disabled={busy} onClick={() => void onUnbind()}>解绑并删除凭据</button><button className="primary" disabled={busy} onClick={() => void onSync()}>{busy ? "同步中…" : "同步未读邮件"}</button></div></section>;
  }

  return <section className="panel account-panel"><div className="section-heading"><div><h2>绑定一个 QQ 邮箱</h2><p>请使用 QQ 邮箱生成的客户端授权码，不要填写 QQ 登录密码。</p></div><Badge tone="info">单账户</Badge></div><label>QQ 邮箱地址<input type="email" value={email} onChange={(event) => setEmail(event.target.value)} placeholder="example@qq.com" autoComplete="email" /></label><label>客户端授权码<input type="password" value={authorizationCode} onChange={(event) => setAuthorizationCode(event.target.value)} placeholder="不是 QQ 登录密码" autoComplete="new-password" /></label><p className="security-note">点击绑定时只执行 IMAP/SMTP 登录与 NOOP 检查，不会发送测试邮件。验证成功后授权码才会加密保存。</p><button className="primary wide" disabled={busy || !email || !authorizationCode} onClick={async () => { await onBind(email, authorizationCode); setAuthorizationCode(""); }}>{busy ? "正在验证连接…" : "验证并绑定"}</button></section>;
}
