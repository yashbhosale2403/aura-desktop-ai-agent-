# Security Policy

AURA interacts with microphones, screen content, local files, Windows system features, and external AI services. Treat security and privacy as core product requirements.

## Supported versions

Security fixes are developed against the latest code on the default branch. Older source snapshots and locally built installers may not receive fixes; update to the latest supported version when a security update is announced.

## Reporting a vulnerability

Please do not report exploitable vulnerabilities in public issues, discussions, screenshots, or pull requests.

1. Use GitHub's **Report a vulnerability** flow from the repository's **Security** tab when private vulnerability reporting is available.
2. If that option is not available, contact the maintainer privately through the GitHub profile: [@yashbhosale2403](https://github.com/yashbhosale2403).
3. Include the affected component, version or commit, operating system, reproduction steps, impact, and any safe proof of concept.
4. Avoid attaching real credentials, personal documents, recordings, or unredacted logs.

Please allow reasonable time for acknowledgement and coordinated remediation. Do not publicly disclose the issue until a fix or coordinated disclosure plan is in place.

## Privacy and security design

### Windows desktop application

- **Credential storage:** desktop Gemini credentials are stored through Windows Credential Manager using the operating system's user-scoped protection.
- **Microphone behavior:** the desktop application is designed for push-to-talk use and keeps microphone capture inactive while idle unless the user explicitly enables the optional wake-word feature.
- **Local data:** history, notes, settings, and downloaded model files are stored on the local machine.
- **Diagnostics:** log filters redact common API-key and token patterns before writing logs. Redaction is a safeguard, not a guarantee that every sensitive value will be removed.

### Cloud Workspace and Cloud Mode

- Prompts, screenshots, and documents submitted through Cloud Mode or the Cloud Workspace are transmitted to the configured Gemini service for processing.
- Cloud credentials must be provided through environment variables or a managed secret store. Never place production credentials in frontend code, source files, Docker images, or commits.
- Public deployments should use access control, explicit allowed origins, rate limits, and the deployment guidance in [cloudrun/docs/SECURITY.md](cloudrun/docs/SECURITY.md).
- The Cloud Workspace does not remotely control the user's local Windows desktop.

## User precautions

- Review an AI-requested desktop action before allowing it to affect important files or system settings.
- Use local inference when content should not be sent to an external AI service, subject to the behavior of the selected local model and enabled tools.
- Do not share raw diagnostic logs without checking them for personal data and credentials.
- Do not expose a Cloud Workspace deployment without reviewing its authentication and abuse-protection settings.

## Scope

This policy covers the AURA source repository and the desktop, Cloud Workspace, and website code maintained here. Third-party services, AI models, package registries, and operating-system components are governed by their respective security policies.