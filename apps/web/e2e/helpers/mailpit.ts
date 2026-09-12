interface MailpitAddress {
  Address: string;
}

interface MailpitSummary {
  ID: string;
  Subject: string;
  To: MailpitAddress[];
  Created: string;
}

interface MailpitList {
  messages: MailpitSummary[];
}

export interface MailpitMessage extends MailpitSummary {
  Text: string;
}

const mailpitUrl = process.env.VEPNA_E2E_MAILPIT_URL ?? "http://127.0.0.1:8025";

export async function waitForMail({
  recipient,
  subject,
  createdAfter,
  timeoutMs = 10_000,
}: {
  recipient: string;
  subject: string;
  createdAfter: number;
  timeoutMs?: number;
}): Promise<MailpitMessage> {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const response = await fetch(`${mailpitUrl}/api/v1/messages`);
    if (!response.ok) throw new Error(`Mailpit list failed with ${response.status}`);
    const list = (await response.json()) as MailpitList;
    const match = list.messages.find(
      (message) =>
        message.Subject === subject &&
        Date.parse(message.Created) >= createdAfter &&
        message.To.some((address) => address.Address.toLowerCase() === recipient.toLowerCase()),
    );
    if (match) {
      const detail = await fetch(`${mailpitUrl}/api/v1/message/${encodeURIComponent(match.ID)}`);
      if (!detail.ok) throw new Error(`Mailpit message failed with ${detail.status}`);
      return (await detail.json()) as MailpitMessage;
    }
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
  throw new Error(`Timed out waiting for ${subject} to ${recipient}`);
}

export function actionUrl(message: MailpitMessage, route: string): string {
  const escapedRoute = route.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const match = message.Text.match(new RegExp(`https?://\\S+${escapedRoute}#\\S+`));
  if (!match) throw new Error(`No ${route} action URL found in Mailpit message`);
  return match[0].trim();
}
