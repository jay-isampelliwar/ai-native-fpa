# Deploy the backend to AWS (free tier)

One EC2 machine runs `api`, `outbox`, `agent-worker`, `memory-worker`, `document-worker` and Caddy.
Postgres is on Neon. Redis is on Upstash. Uploaded files are in S3.

Region is `us-west-2` (Oregon), near Neon on AWS `us-west-2`.

## Stay at $0

- Machine type must say **Free tier eligible**, for example `t3.micro`.
- Disk must be **gp3**, 30 GB or less.
- Use the auto-assigned public IP. Do not create an Elastic IP.
- No load balancer, no NAT gateway, no RDS, no ElastiCache.
- One S3 bucket. Free tier covers 5 GB.
- Set a **Budget** alert at $1 in **Billing → Budgets**.

## 1. Create the S3 bucket

1. Console → **S3 → Create bucket**.
2. Name it, for example `finmate-uploads-<your-name>`. Region `us-west-2`.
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

1. Console → **EC2 → Launch instance**. Region `us-west-2`.
2. Name `finmate-api`.
3. Image: **Amazon Linux 2023**.
4. Type: a **Free tier eligible** one, for example `t3.micro`.
5. Key pair: create one, for example `finmate.pem`. Keep the file safe.
6. Network: tick **Allow SSH from My IP**, **Allow HTTPS** and **Allow HTTP**.
7. Storage: 30 GB **gp3**.
8. **Advanced details → IAM instance profile**: pick `finmate-ec2`.
9. **Advanced details → Metadata response hop limit**: set `2`.
10. Click **Launch instance**. Note the **Public IPv4 address**, for example `34.123.45.67`.

Hop limit `2` lets the Docker containers reach the IAM role.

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
REDIS_URL=<the Upstash rediss:// URL>
COOKIE_SECURE=true
API_DOMAIN=34-123-45-67.sslip.io
S3_BUCKET=finmate-uploads-<your-name>
S3_REGION=us-west-2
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

## Update after a code change

```bash
cd ~/ai-native-fpa && git pull
cd backend
docker compose --env-file .env.prod up -d --build
```

Run `alembic upgrade head` again when a new migration is added.

## Debug

```bash
docker compose --env-file .env.prod ps
docker compose --env-file .env.prod logs -f --tail 100 agent-worker
free -h
```

If uploads fail with `NoCredentialsError`, check the IAM role and the hop limit in step 3.

## If the machine is stopped and started

The public IP changes. Update `API_DOMAIN` and `BACKEND_ORIGIN`, then `up -d` again.
