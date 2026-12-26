import { readFileSync } from 'node:fs'
import nodemailer from 'nodemailer'

// One request per process, supplied by FastAPI through a private pipe.
try {
  const { host, port, timeout, auth, message } = JSON.parse(readFileSync(0, 'utf8'))
  const transport = nodemailer.createTransport({
    host,
    port,
    auth,
    secure: port === 465,
    requireTLS: port !== 465,
    connectionTimeout: timeout,
    greetingTimeout: timeout,
    socketTimeout: timeout,
    disableFileAccess: true,
    disableUrlAccess: true,
  })

  if (message === null) {
    await transport.verify()
  } else {
    const info = await transport.sendMail(message)
    if (info.accepted.length !== 1) throw new Error('Recipient rejected')
  }
  process.stdout.write('OK')
} catch (error) {
  // SMTP responses can include addresses and other sensitive data.
  process.stdout.write(error.code === 'EAUTH' ? 'AUTH' : 'FAILED')
  process.exitCode = 1
}
