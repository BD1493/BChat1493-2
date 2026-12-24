# How to create a Discord server for B-Chat1493 (complete beginner guide)

You don't need any experience. This takes about 30 minutes. Do the steps in order.

## Part 1 — Make a Discord account (skip if you have one)
1. Go to **https://discord.com** and click **Login → Register** (or download the Discord app for your phone/PC).
2. Enter an email, a display name, a **username**, a strong password and your birthday (you must be 13 or older — same rule as B-Chat1493).
3. Open the email Discord sends you and click **Verify**.
4. **Turn on two-factor authentication** (User Settings ⚙️ → *My Account* → *Enable Authenticator App*). Do this *before* you run a server — if your account is hacked, so is your server.

## Part 2 — Create the server
1. On the left side of Discord you'll see a column of round icons. Click the big green **➕ (Add a Server)**.
2. Choose **Create My Own**, then **For a club or community**.
3. Name it **B-Chat1493** (or "B-Chat1493 Community"). Optionally upload your logo (use the same `logo.png` as the website). Click **Create**.

## Part 3 — Set up channels (the rooms)
Discord organises channels in **categories**. Make this structure (right-click the server name → **Create Category** / **Create Channel**):

| Category | Channels (text unless noted) |
|---|---|
| 📌 START HERE | `#welcome`, `#rules`, `#announcements` (set to *Announcement* type if offered), `#roles-and-help` |
| 💬 COMMUNITY | `#general`, `#introductions`, `#memes`, `#off-topic` |
| 🛠 B-CHAT1493 | `#site-news`, `#bug-reports`, `#feature-ideas`, `#support` |
| 🎮 FUN | `#games`, `#music-and-radio`, `#movies-and-tv`, `#books`, `#creations` (art, beats, code, pixel art) |
| 🔊 VOICE | `General` (voice), `Hangout` (voice), `Study room` (voice) |
| 🛡 STAFF (private) | `#mod-chat`, `#mod-log` |

Tips: channel names are lowercase with dashes. To make a channel private, create it, click ⚙️ → **Permissions** → turn **Private Channel** on, and choose which roles can see it (only Admin/Moderator for STAFF).

## Part 4 — Roles (who can do what)
Server name ▾ → **Server Settings → Roles → Create Role**.
1. **Admin** (you): give it *Administrator*. Keep this role for yourself only.
2. **Moderator**: give *Manage Messages, Kick Members, Ban Members, Timeout Members, Mute Members, Manage Threads*. **Do not** give Administrator.
3. **Member**: the default role everyone gets. Allow *View Channels, Send Messages, Read History, Add Reactions, Attach Files, Embed Links, Connect, Speak*.
4. Optional fun roles: **Creator**, **Gamer**, **Reader**, **Verified on B-Chat** (give manually when someone shows their B-Chat1493 username).
5. Drag the roles so the order is: Admin → Moderator → (fun roles) → Member.
6. In **@everyone** permissions, *turn OFF*: Mention @everyone/@here/All Roles, Create Invite (optional), Manage Webhooks, Manage Channels. People should only be able to read and chat.

## Part 5 — Safety settings (important: your community includes teenagers)
**Server Settings → Safety Setup:**
- **Verification Level:** *Medium* or *High* (account must be registered for 5+ minutes / be a member for 10+ minutes). Turn on *Require verified email*.
- **Explicit Media Content Filter:** *Scan media content from all members*.
- **AutoMod** (Safety → AutoMod): enable *Block Commonly Flagged Words*, *Block Mention Spam*, and *Block Suspected Spam Content*. Send alerts to `#mod-log`.
- **Enable Community** (Server Settings → *Enable Community*): follow the wizard — pick `#rules` as the rules channel and `#announcements` as the updates channel. This unlocks Welcome Screen, Server Insights and *Rules Screening* (new members must agree to the rules first).
- Make sure no channel is marked **age-restricted/NSFW**. This is a 13+ family-friendly server.
- Tell moderators: **never DM minors privately about personal things**, never ask for photos, and report anything serious to Discord (right-click message → *Report*) and to the site admin.

## Part 6 — Welcome message and rules
Paste this into `#rules` (edit it as you like):

```
Welcome to B-Chat1493! 🎉
1. Be kind. No harassment, hate or bullying.
2. 13+ only. Keep everything family-friendly — no NSFW, no gore.
3. No spam, scams, advertising or self-promo without permission.
4. Don't share private info (yours or anyone else's): passwords, addresses, phone numbers, photos of people.
5. No piracy: don't post links to stolen movies, music or books. Share things you made!
6. BC Coins have no cash value — never trade or sell them for money.
7. Listen to moderators. Disagree politely in #support.
8. Found a bug? Use #bug-reports. Have an idea? Use #feature-ideas.
Breaking the rules = warning → timeout → ban.
```
And in `#welcome`:
```
👋 Hi and welcome! Read #rules, say hi in #introductions, and jump into the site: https://bchat1493.onrender.com
```

## Part 7 — Make the invite link and put it on the website
1. Hover over a channel (e.g. `#welcome`) and click the **👤+ Invite** icon (or right-click the server → **Invite People**).
2. Click **Edit invite link** at the bottom. Set **Expire After: Never** and **Max number of uses: No limit**. Click **Generate a New Link**.
3. Copy the link — it looks like `https://discord.gg/AbC123x`.
4. Open `templates/_base.html` in your project, find `https://discord.gg/your-invite-here` and replace it with your link. (There's one 💬 icon in the header.) Commit and push to GitHub — Render redeploys automatically.
5. Pin the invite in `#welcome` too.

## Part 8 — Keep it running well
- **Mobile app:** install Discord on your phone and turn on notifications for `#mod-chat` and `#bug-reports` only.
- **Backup admin:** when you trust someone, give them Moderator — not Admin. Never share your password or the Admin role.
- **Weekly routine (10 minutes):** read `#mod-log`, clear spam, post one update in `#announcements` (copy from the site's News page), thank people for bug reports.
- **Connect it to the site:** post new passes, surveys and updates from the News tab into `#site-news`; when you run a survey on the site, link it in `#announcements`.
- **If someone is in danger or being threatened:** don't try to handle it alone — report to Discord Trust & Safety and contact local authorities.

You're done! 🎉 Your community has a home.
