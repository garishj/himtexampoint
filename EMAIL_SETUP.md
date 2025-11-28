# HIMT ExamPoint - Email Configuration Guide

## Overview
The platform sends automated welcome emails to users when their accounts are created. The emails include:
- HIMT Logo
- Welcome message
- Login credentials (email and password)
- Direct login link
- Security notice

## Email Configuration

### For Gmail (Recommended for Testing)

1. **Enable 2-Factor Authentication** on your Gmail account:
   - Go to Google Account Settings
   - Security → 2-Step Verification → Turn On

2. **Generate App Password**:
   - Go to Google Account Settings
   - Security → 2-Step Verification → App passwords
   - Select "Mail" and "Other (Custom name)"
   - Name it "HIMT ExamPoint"
   - Copy the 16-character password

3. **Update Configuration**:
   Edit `/app/backend/.env` file:
   ```env
   MAIL_USERNAME="your-gmail@gmail.com"
   MAIL_PASSWORD="your-16-char-app-password"
   MAIL_FROM="your-gmail@gmail.com"
   MAIL_FROM_NAME="HIMT ExamPoint"
   MAIL_PORT=587
   MAIL_SERVER="smtp.gmail.com"
   MAIL_STARTTLS=True
   MAIL_SSL_TLS=False
   ```

4. **Restart Backend**:
   ```bash
   sudo supervisorctl restart backend
   ```

### For Custom SMTP Server

Update `/app/backend/.env`:
```env
MAIL_USERNAME="your-email@yourdomain.com"
MAIL_PASSWORD="your-smtp-password"
MAIL_FROM="noreply@yourdomain.com"
MAIL_FROM_NAME="HIMT ExamPoint"
MAIL_PORT=587
MAIL_SERVER="smtp.yourdomain.com"
MAIL_STARTTLS=True
MAIL_SSL_TLS=False
```

## Testing Email Delivery

1. Create a test user from Super Admin panel
2. Check the logs:
   ```bash
   tail -f /var/log/supervisor/backend.err.log | grep email
   ```
3. Verify email received in inbox (check spam folder)

## Email Template Customization

The email template is located at:
`/app/backend/templates/welcome_email.html`

You can customize:
- Logo URL
- Colors and branding
- Welcome message
- Footer text

## Current Email Features

✅ Automated emails on user creation
✅ HTML template with HIMT branding
✅ Embedded HIMT logo
✅ Secure credential delivery
✅ Direct login link
✅ Security warnings
✅ Professional styling
✅ Mobile-responsive design

## Troubleshooting

**Email not sending?**
1. Check SMTP credentials in .env file
2. Verify Gmail App Password is correct (16 characters, no spaces)
3. Check backend logs for errors
4. Ensure Gmail "Less secure app access" is not blocking

**Email goes to spam?**
1. Use a verified domain email (not Gmail for production)
2. Set up SPF and DKIM records
3. Use a professional email service provider

**Need production email service?**
Consider:
- SendGrid (99/month for 100k emails)
- Amazon SES (pay as you go)
- Mailgun (starts free)
- Postmark (100 emails/month free)

## Current Status

✅ Email functionality fully implemented
⚠️ Requires SMTP configuration to send actual emails
✅ Falls back gracefully if email fails (user still created)
✅ Logs all email sending attempts

**Note**: Currently configured with placeholder credentials. Update with actual SMTP credentials to enable email sending.
