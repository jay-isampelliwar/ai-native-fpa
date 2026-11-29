# Deploy the backend to AWS (free tier)

One EC2 machine runs `api`, `outbox`, `agent-worker`, `memory-worker`, `document-worker` and Caddy.
Postgres is on Neon. Redis is on Upstash. Uploaded files are in S3.

Region is `ap-southeast-2` (Sydney). The AWS free plan keeps an account in one region.
Create Neon and Upstash in AWS `ap-southeast-2` too, so every call stays close.

## Stay at $0

- Machine type must say **Free tier eligible**. Use `t3.micro`.
- Disk must be **gp3**, 20 GB.
- Credit specification must be **Standard**, so CPU bursts never bill extra.
- Use the auto-assigned public IP. Do not create an Elastic IP.
- No load balancer, no NAT gateway, no RDS, no ElastiCache.
- One S3 bucket. Free tier covers 5 GB.
- Create a **Zero spend budget** in **Billing → Budgets**, with your email.

## 1. Create the S3 bucket

1. Console → **S3 → Create bucket**.
2. Name it, for example `finmate-uploads-<your-name>`. Region `ap-southeast-2`.
3. Keep **Block all public access** ticked.
4. Click **Create bucket**.

## 2. Create the IAM role

The role lets the machine read and write the bucket. No keys go in `.env.prod`.

1. Console → **IAM → Policies → Create policy → JSON**.
2. Paste [s3-policy.json](s3-policy.json). Change `YOUR_BUCKET` to your bucket name.
3. Name it `finmate-uploads`. Click **Create policy**.
4. **IAM → Roles → Create role**. Trusted entity: **AWS service → EC2**.
5. Attach `finmate-uploads`. Name the role `finmate-ec2`. Click **Create role**.

## 3. Create the EC2 machine

1. Console → **EC2 → Launch instance**. Region `ap-southeast-2`.
2. Name `finmate-api`.
3. Image: **Amazon Linux 2023 AMI**, **64-bit (x86)**.
4. Type: `t3.micro`.
5. Key pair: create one, for example `finmate.pem`. Keep the file safe.
6. Network: tick **Allow SSH from My IP**, **Allow HTTPS** and **Allow HTTP**.
7. Storage: 20 GB **gp3**.
8. **Advanced details → IAM instance profile**: pick `finmate-ec2`.
9. **Advanced details → Credit specification**: **Standard**.
10. Click **Launch instance**. Note the **Public IPv4 address**, for example `34.123.45.67`.

Amazon Linux 2023 sets the metadata hop limit to `2`. That lets the Docker containers reach the IAM role.

If you skipped step 8, attach the role later: **Actions → Security → Modify IAM role**.

## 4. Install Docker and swap

From your Mac:

```bash
chmod 400 finmate.pem
scp -i finmate.pem backend/deploy/setup-ec2.sh ec2-user@34.123.45.67:~
ssh -i finmate.pem ec2-user@34.123.45.67
bash setup-ec2.sh
exit
```

Log in again so the `docker` group applies.

## 5. Copy the code and the prod env

On the machine:

```bash
git clone https://github.com/<you>/ai-native-fpa.git
```

From your Mac:

```bash
scp -i finmate.pem backend/.env.prod ec2-user@34.123.45.67:~/ai-native-fpa/backend/.env.prod
```

`.env.prod` must have:

```
ENVIRONMENT=production
OPENAI_API_KEY=<your key>
JWT_SECRET=<a long random string>
DATABASE_URL=<the Neon URL>
REDIS_URL=<the Upstash rediss:// URL, not the redis-cli command>
COOKIE_SECURE=true
API_DOMAIN=34-123-45-67.sslip.io
S3_BUCKET=finmate-uploads-<your-name>
S3_REGION=ap-southeast-2
REDIS_BLOCK_MS=60000
OUTBOX_IDLE_SLEEP_SECONDS=1800
RUN_SWEEP_INTERVAL_SECONDS=1800
```

`API_DOMAIN` is the public IP with dashes, plus `.sslip.io`. It needs no setup.

The last three slow the idle loops, so Neon can sleep and Upstash stays under its free limit.
Memories save up to 30 minutes late. Chat itself is not delayed.

## 6. Migrate and start

On the machine, in `~/ai-native-fpa/backend`:

```bash
docker compose --env-file .env.prod build
docker compose --env-file .env.prod run --rm api alembic upgrade head
docker compose --env-file .env.prod up -d
```

Check: `curl https://34-123-45-67.sslip.io/health`

Then upload one file in the app. It should show in the S3 bucket under your user id.

## 7. Point the frontend at it

On the frontend host, set `BACKEND_ORIGIN=https://34-123-45-67.sslip.io` and redeploy.

## 8. CI/CD

[.github/workflows/backend.yml](../../.github/workflows/backend.yml) runs on every change under `backend/`.

- Pull request: tests run on Postgres 18 with pgvector, and Redis.
- Push to `main`: tests, then the image goes to GHCR, then the machine deploys it.
- The deploy runs [deploy.sh](deploy.sh) through AWS SSM. No SSH port, no stored keys.
- `deploy.sh` pulls the image, runs `alembic upgrade head`, restarts and removes old images.
- Last, the workflow calls `/health` on the live address.

One-time setup:

1. **IAM → Roles →** your EC2 role **→ Add permissions**: attach `AmazonSSMManagedInstanceCore`.
2. **Systems Manager → Fleet Manager**: wait until the machine shows as **Online**.
3. **IAM → Identity providers → Add provider → OpenID Connect**.
   URL `https://token.actions.githubusercontent.com`, audience `sts.amazonaws.com`.
4. **IAM → Roles → Create role → Custom trust policy**: paste [github-trust-policy.json](github-trust-policy.json).
   Change `YOUR_ACCOUNT_ID`. Name the role `finmate-github-deploy`.
5. On that role, **Add permissions → Create inline policy → JSON**: paste [github-deploy-policy.json](github-deploy-policy.json).
   Change `YOUR_ACCOUNT_ID` and `YOUR_INSTANCE_ID`.
6. GitHub repo **→ Settings → Environments → New environment** `production`.
7. In `production`, add secret `AWS_DEPLOY_ROLE_ARN` with the role ARN.
8. In `production`, add variables `EC2_INSTANCE_ID` (like `i-0abc...`) and `API_DOMAIN` (like `13-210-155-164.sslip.io`).
9. After the first build, open the package **ai-native-fpa-backend** on GitHub.
   **Package settings → Change visibility → Public**, so the machine can pull it without a login.

The image has no secrets. `.env` and `.env.prod` are in `.dockerignore`, and CI builds from git only.

The trust policy only lets jobs in the `production` environment of this repo deploy.

## Deploy by hand

On the machine, in `~/ai-native-fpa`:

```bash
git pull
bash backend/deploy/deploy.sh
```

This pulls the `latest` image. To build on the machine instead:
`docker compose --env-file .env.prod up -d --build` in `backend/`.

## Debug

```bash
docker compose --env-file .env.prod ps
docker compose --env-file .env.prod logs -f --tail 100 agent-worker
free -h
```

If uploads fail with `NoCredentialsError`, check the IAM role in step 3.
Inside a container, `python -c "import boto3; print(boto3.client('sts').get_caller_identity()['Arn'])"` should print the role.

## If the machine is stopped and started

The public IP changes. Update `API_DOMAIN` and `BACKEND_ORIGIN`, then `up -d` again.
