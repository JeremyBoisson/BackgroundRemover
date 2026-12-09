# Publishing BackgroundRemover

GitHub builds the Windows installer (`BackgroundRemover-Setup-<version>.exe`) on its own Windows machines, attaches it to each version you publish, and the installed apps offer the update at their next start. Nothing needs to be compiled on your PC.

## One-time setup (on the GitHub website)

1. **Create the repository.** On github.com (a free account is enough): **+ > New repository**, name `BackgroundRemover`, visibility **Public**, leave "Add a README" unticked, **Create repository**.
   - *Public* means that anyone can see the code and download the installer. The apps need it to check for updates and download them without a password. There is nothing secret in these files.
2. **Upload the files.** On the new, empty repository page, click the link **uploading an existing file**. From File Explorer, open the `BackgroundRemover` folder, select `app`, `models`, `packaging`, `README.txt`, `PUBLISHING.md` and `.gitignore`, and drag them into the browser page. Wait until every file is listed (about 30 files, the largest is 15 MB), then **Commit changes**.
   - Don't upload `Installer.bat`, `Desinstaller.bat`, `install.ps1`, `uninstall.ps1` (old installation by script) or a `.github` folder.
3. **Add the build recipe.** On the repository page: **Add file > Create new file**. In the name box, type `.github/workflows/release.yml` (the `/` create the folders). Open `packaging\release.yml` in Notepad, copy everything, paste it into the big text box, then **Commit changes**.
4. **Test build (optional, recommended).** On the repository page, open **Actions > Release > Run workflow**, enter `0.9.0`, run. After ~15 minutes, the finished run shows an **Artifacts** section with `BackgroundRemover-Setup-0.9.0`: download it, unzip it, and try the installer.

## Publishing a version

1. **Releases** (right-hand column of the repository page) **> Draft a new release**.
2. **Choose a tag**: type `v1.0.0` (then `v1.1.0`, `v1.2.0`...: always higher than the previous one), **Create new tag**.
3. Title (e.g. `1.0.0`) and the notes: what's new, in a few lines. The app shows these notes in the update window.
4. **Publish release**.
5. About 15 minutes later, `BackgroundRemover-Setup-1.0.0.exe` appears in the release's **Assets** (follow it in the **Actions** tab). From then on:
   - the link to share with the team is `https://github.com/<your-account>/BackgroundRemover/releases/latest`;
   - the apps already installed show "Version 1.0.0 available" at their next start (at most once a day; or right away with Settings > About > Check now).

## Changing the app

Change the files, commit them with GitHub Desktop (**Commit to main**, then **Push origin**), then publish a new version as above. A push alone doesn't build anything: only a published release does.

## Good to know

- **"Windows protected your PC"**: the installer isn't signed with a paid code-signing certificate (around €200 to €400 a year), so SmartScreen warns the first times. Click "More info", then "Run anyway". It fades out as more people install the same file. If needed later, the signing step can be added to `packaging/build.ps1`.
- **Never change** the `AppId` in `packaging/installer.iss`: it is what links an update to the existing installation.
- Build recipe: `.github/workflows/release.yml` runs `packaging/build.ps1`, which writes the version number and the repository name into `app/version.py`, adds the default models, builds the program with PyInstaller (`packaging/BackgroundRemover.spec`), checks that it starts, and builds the installer with Inno Setup (`packaging/installer.iss`).
- The same script can also be run on a Windows PC with Python 3.12:
  `powershell -ExecutionPolicy Bypass -File packaging\build.ps1 -Version 1.0.0 -Repo <your-account>/BackgroundRemover`
- GitHub Actions is free for public repositories.
