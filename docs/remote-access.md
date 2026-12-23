# Phone and remote access

## On your phone with Tailscale

[Tailscale](https://tailscale.com) reaches your machine from your own devices, with HTTPS, without
opening a port. With Tailscale installed on the machine and on the phone:

1. Set your Ebbflow password (see [Password](user-guide.md#password)).
2. Publish the app inside your tailnet. The command differs between Tailscale versions, so check
   `tailscale serve --help` for yours:

   ```sh
   tailscale serve --bg 3000   # https://<machine>.<tailnet>.ts.net -> 127.0.0.1:3000
   ```

3. Tell Ebbflow that name, in a `.env` file next to `docker-compose.yml`, and restart with
   `docker compose up -d`:

   ```sh
   EBBFLOW_ALLOWED_HOSTS=localhost,127.0.0.1,backend,<machine>.<tailnet>.ts.net
   NUXT_ALLOWED_HOSTS=localhost,127.0.0.1,<machine>.<tailnet>.ts.net
   EBBFLOW_COOKIE_SECURE=true
   ```

   With `EBBFLOW_COOKIE_SECURE=true` the session cookie is only sent over HTTPS, so logging in on
   plain `http://127.0.0.1:3000` may stop working in some browsers. Use the `ts.net` address then.
4. Open `https://<machine>.<tailnet>.ts.net` on the phone, log in and choose **Add to Home Screen**
   (iOS: share menu; Android: browser menu). Ebbflow then opens like an app. It needs the
   connection to your machine: nothing is stored for offline use.

Leave the ports bound to `127.0.0.1`; `tailscale serve` does not need more. Do **not** use
`tailscale funnel`: it publishes the app to the whole internet, which Ebbflow is not built for.

## Opening Ebbflow under another name

Backend and frontend only answer to known host names. To open Ebbflow under another name (a LAN
name or IP), add that name to both, in `.env`:

```sh
EBBFLOW_ALLOWED_HOSTS=localhost,127.0.0.1,backend,my-host   # backend; keep `127.0.0.1` (healthcheck) and `backend` (proxy)
NUXT_ALLOWED_HOSTS=localhost,127.0.0.1,my-host              # frontend
```

For anything but the Tailscale setup above you also have to publish the ports beyond `127.0.0.1`
yourself. Without HTTPS the password and your data then cross the network readably, so this is not
recommended. Why the name checks: without them a website you visit could reach your local Ebbflow
through your browser (DNS rebinding).
