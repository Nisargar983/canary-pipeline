# Self-Healing Canary Pipeline

A new version first gets 10% of traffic. Prometheus watches its error rate, latency and memory.
If any limit is crossed, Argo Rollouts aborts and returns all traffic to the stable version.

    git push -> GitHub Actions (test, build, Trivy scan, push image, update k8s/rollout.yaml)
             -> Argo CD syncs the cluster -> Argo Rollouts canary
                                               ^ Prometheus metrics, k6 load, Grafana graphs

| Check       | Limit          | Demo fault            |
|-------------|----------------|-----------------------|
| Error rate  | below 5%       | ERROR_RATE = "0.3"    |
| p95 latency | below 0.5 s    | LATENCY_MS = "800"    |
| Memory      | below 150 MB   | LEAK_KB = "200"       |

## 1. Install (Windows PowerShell, once)

    winget install Git.Git
    winget install Docker.DockerDesktop
    winget install Kubernetes.kubectl
    winget install Kubernetes.minikube

Download `kubectl-argo-rollouts-windows-amd64` from
https://github.com/argoproj/argo-rollouts/releases/latest , rename it to
`kubectl-argo-rollouts.exe` and put it in a folder on your PATH.
Restart the laptop and open Docker Desktop.

## 2. Push to GitHub

Create an empty **public** repository named `canary-pipeline` on github.com, then in this folder:

    git init -b main
    git add .
    git commit -m "Canary pipeline"
    git remote add origin https://github.com/Nisargar983/canary-pipeline.git
    git push -u origin main

Wait for the green tick in the **Actions** tab. Then open your profile > Packages > canary-app >
Package settings > Change visibility > **Public**. Get the manifest that Actions updated:

    git pull

If the "git push" step in Actions fails: repo Settings > Actions > General >
Workflow permissions > Read and write.

## 3. Start the cluster

    minikube start --cpus=4 --memory=4096
    kubectl create namespace argo-rollouts
    kubectl apply -n argo-rollouts -f https://github.com/argoproj/argo-rollouts/releases/latest/download/install.yaml
    kubectl create namespace argocd
    kubectl apply -n argocd --server-side --force-conflicts -f https://raw.githubusercontent.com/argoproj/argo-cd/stable/manifests/install.yaml
    kubectl wait -n argocd --for=condition=Available deployment --all --timeout=600s
    git pull
    kubectl apply -f argocd/application.yaml
    kubectl argo rollouts status canary-app

Argo CD now deploys everything in `k8s/`. The first version goes straight to 100%.

## 4. Open the dashboards (one terminal each, keep open)

    kubectl argo rollouts get rollout canary-app --watch
    kubectl port-forward svc/grafana 3000                  # http://localhost:3000/d/canary
    kubectl port-forward svc/argocd-server -n argocd 8080:443   # https://localhost:8080

Argo CD user is `admin` (accept the certificate warning). Get the password with:

    $p = kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath="{.data.password}"
    [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($p))

## 5. Demo: a good release

Change the message in `app/app.py`, then

    git pull --rebase --autostash
    git commit -am "New message"
    git push

Wait for the green tick in Actions, then start traffic and tell Argo CD to deploy:

    kubectl delete job k6-load --ignore-not-found
    kubectl apply -f loadtest/loadtest.yaml

In Argo CD click **Refresh** (or wait about 3 minutes).
Expected: 10% -> 50% -> 100%, status Healthy.

## 6. Demo: a bad release and automatic rollback

    git pull

In `k8s/rollout.yaml` set `ERROR_RATE` to `"0.3"`, then

    git commit -am "Bad release"
    git push
    kubectl delete job k6-load --ignore-not-found
    kubectl apply -f loadtest/loadtest.yaml

Click **Refresh** in Argo CD. After about 1 minute the analysis fails, the new pod is removed and
the status shows **Degraded** (new version rejected, old version still serving).
Reset with `git revert --no-edit HEAD` and `git push`, then **Refresh**.
Repeat with the latency and memory faults from the table.

## Tools used

| Tool | Job |
|---|---|
| Git and GitHub | Store the code and manifests |
| GitHub Actions | Run the CI pipeline |
| Docker | Package the app |
| Trivy | Block images with critical, fixable vulnerabilities |
| Argo CD | Deploy from Git automatically (GitOps) |
| Kubernetes (Minikube) | Run the containers |
| Argo Rollouts | Canary release and rollback |
| Prometheus | Collect metrics |
| Grafana | Show graphs of old and new versions |
| k6 | Generate load |

## Useful during the viva

    kubectl argo rollouts dashboard          # web view at http://localhost:3100
    kubectl port-forward svc/prometheus 9090 # graphs at http://localhost:9090
    kubectl get analysisrun
    kubectl logs job/k6-load

**Why is one pod 10%?** There are 10 replicas and the Service spreads requests across them.
This is approximate. Exact percentages need an ingress controller or service mesh.

**Why are unit tests not enough?** They check logic once. Slow responses and memory leaks only
show up under repeated traffic.

**Why does k6 run inside the cluster?** A port-forward sends everything to one pod, so the new
pod might get no traffic.

**Why Argo CD?** GitHub's servers cannot reach Minikube on a laptop. Argo CD runs inside the
cluster and pulls changes from GitHub.
