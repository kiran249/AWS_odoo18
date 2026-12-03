
pipeline {
    agent any

    options {
        timestamps()
        disableConcurrentBuilds()
        skipDefaultCheckout(true)
        timeout(time: 60, unit: 'MINUTES')
    }

    parameters {
        string(
            name: 'MODULES',
            defaultValue: 'just_todo,tbip_one2many_searchable',
            description: 'Comma-separated Odoo module names'
        )

        choice(
            name: 'ACTION',
            choices: ['INSTALL', 'UPGRADE'],
            description: 'Select module installation or upgrade'
        )
    }

    environment {
        GITHUB_REPO = 'https://github.com/kiran249/odoo18-custom-addons.git'
        GITHUB_BRANCH = 'main'

        DOCKER_IMAGE = 'rkiranreddy0296/odoo18-custom-addons'
        DOCKER_EXE = 'C:\\Program Files\\Docker\\Docker\\resources\\bin\\docker.exe'

        K8S_NAMESPACE = 'odoo18'
        K8S_DEPLOYMENT = 'odoo'
        K8S_CONTAINER = 'odoo'
        K8S_JOB = 'odoo-module-install'

        DB_SERVICE = 'postgres'
        DB_NAME = 'test-db'
        DB_SECRET = 'odoo-db-secret'
    }

    stages {

        stage('Checkout') {
            steps {
                echo 'Checking out GitHub repository'

                checkout([
                    $class: 'GitSCM',
                    branches: [[name: "*/${GITHUB_BRANCH}"]],
                    userRemoteConfigs: [[
                        url: "${GITHUB_REPO}",
                        credentialsId: 'github-credentials'
                    ]]
                ])

                powershell '''
                    Write-Host "Checkout completed."
                    Write-Host "Workspace: $env:WORKSPACE"

                    if (!(Test-Path "custom-addons")) {
                        throw "custom-addons directory not found."
                    }

                    if (!(Test-Path "docker/Dockerfile")) {
                        throw "docker/Dockerfile not found."
                    }

                    Get-ChildItem "custom-addons" -Directory |
                        Select-Object -ExpandProperty Name
                '''
            }
        }

        stage('Validate Modules') {
            steps {
                echo 'Validating selected Odoo modules'

                powershell '''
                    $modules = $env:MODULES -split ','

                    if (!$modules -or $modules.Count -eq 0) {
                        throw "No modules selected."
                    }

                    foreach ($module in $modules) {
                        $module = $module.Trim()

                        if ($module -notmatch '^[A-Za-z0-9_]+$') {
                            throw "Invalid module name: $module"
                        }

                        $modulePath = Join-Path "custom-addons" $module
                        $manifest = Join-Path $modulePath "__manifest__.py"

                        if (!(Test-Path $modulePath -PathType Container)) {
                            throw "Module directory not found: $modulePath"
                        }

                        if (!(Test-Path $manifest -PathType Leaf)) {
                            throw "Manifest missing for module: $module"
                        }

                        Write-Host "Validated: $module"
                    }

                    if ($env:ACTION -notin @("INSTALL", "UPGRADE")) {
                        throw "Invalid ACTION selected."
                    }

                    Write-Host "Module validation successful."
                '''
            }
        }

        stage('Environment Check') {
            steps {
                echo 'Checking Docker, Kubernetes and Git'

                powershell '''
                    $docker = $env:DOCKER_EXE

                    if (!(Test-Path $docker)) {
                        throw "Docker executable not found."
                    }

                    & $docker version
                    if ($LASTEXITCODE -ne 0) {
                        throw "Docker is not available."
                    }

                    kubectl version --client
                    if ($LASTEXITCODE -ne 0) {
                        throw "kubectl is not available."
                    }

                    git --version
                    if ($LASTEXITCODE -ne 0) {
                        throw "Git is not available."
                    }

                    Write-Host "Environment checks passed."
                '''
            }
        }

        stage('Build Docker Image') {
            steps {
                echo 'Building custom-addons Docker image'

                powershell '''
                    $docker = $env:DOCKER_EXE

                    $imageTag = "$env:DOCKER_IMAGE`:$env:BUILD_NUMBER"
                    $latestTag = "$env:DOCKER_IMAGE`:latest"

                    & $docker build `
                        -t $imageTag `
                        -t $latestTag `
                        -f "docker/Dockerfile" .

                    if ($LASTEXITCODE -ne 0) {
                        throw "Docker image build failed."
                    }

                    Write-Host "Image built: $imageTag"

                    # Verify every selected module is present in the image.
                    $modules = $env:MODULES -split ','

                    foreach ($module in $modules) {
                        $module = $module.Trim()

                        $manifestPath = "/mnt/extra-addons/$module/__manifest__.py"
                        $checkCommand = "test -f '$manifestPath'"

                        & $docker run --rm `
                            --entrypoint sh `
                            $imageTag `
                            -c $checkCommand

                        if ($LASTEXITCODE -ne 0) {
                            throw "Module $module is missing from the Docker image. Check .dockerignore and Docker build context."
                        }

                        Write-Host "Verified image module: $module"
                    }

                    Write-Host "Docker image verification passed."
                '''
            }
        }

        stage('Docker Hub Login') {
            steps {
                echo 'Logging in to Docker Hub'

                withCredentials([
                    usernamePassword(
                        credentialsId: 'dockerhub-credentials-new',
                        usernameVariable: 'DOCKER_USER',
                        passwordVariable: 'DOCKER_TOKEN'
                    )
                ]) {
                    powershell '''
                        $cmd = 'echo %DOCKER_TOKEN%| "%DOCKER_EXE%" login --username "%DOCKER_USER%" --password-stdin'

                        $process = Start-Process `
                            -FilePath "cmd.exe" `
                            -ArgumentList "/d", "/s", "/c", "`"$cmd`"" `
                            -Wait `
                            -PassThru `
                            -NoNewWindow

                        if ($process.ExitCode -ne 0) {
                            throw "Docker Hub authentication failed."
                        }

                        Write-Host "Docker Hub login successful."
                    '''
                }
            }
        }

        stage('Push Docker Image') {
            steps {
                echo 'Pushing Docker images'

                powershell '''
                    $docker = $env:DOCKER_EXE

                    $imageTag = "$env:DOCKER_IMAGE`:$env:BUILD_NUMBER"
                    $latestTag = "$env:DOCKER_IMAGE`:latest"

                    & $docker push $imageTag

                    if ($LASTEXITCODE -ne 0) {
                        throw "Build-number image push failed."
                    }

                    & $docker push $latestTag

                    if ($LASTEXITCODE -ne 0) {
                        throw "Latest image push failed."
                    }

                    Write-Host "Docker images pushed successfully."
                '''
            }
        }

        stage('Kubernetes Module Deployment') {
            steps {
                echo 'Creating PostgreSQL backup and installing Odoo modules'

                withCredentials([
                    file(
                        credentialsId: 'kubeconfig-odoo',
                        variable: 'KUBECONFIG_FILE'
                    )
                ]) {
                    powershell '''
                        $ErrorActionPreference = "Stop"

                        $env:KUBECONFIG = $env:KUBECONFIG_FILE

                        $namespace = $env:K8S_NAMESPACE
                        $dbName = $env:DB_NAME
                        $dbService = $env:DB_SERVICE
                        $secret = $env:DB_SECRET
                        $jobName = $env:K8S_JOB

                        $imageTag = "$env:DOCKER_IMAGE`:$env:BUILD_NUMBER"

                        $modules = ($env:MODULES -split ',' |
                            ForEach-Object { $_.Trim() }) -join ','

                        if ($env:ACTION -eq "INSTALL") {
                            $moduleFlag = "-i"
                        }
                        else {
                            $moduleFlag = "-u"
                        }

                        # Check cluster connection.
                        kubectl cluster-info

                        if ($LASTEXITCODE -ne 0) {
                            throw "Cannot connect to Kubernetes."
                        }

                        # Check namespace.
                        kubectl get namespace $namespace

                        if ($LASTEXITCODE -ne 0) {
                            throw "Namespace not found."
                        }

                        # Check PostgreSQL Service.
                        kubectl get service $dbService -n $namespace

                        if ($LASTEXITCODE -ne 0) {
                            throw "PostgreSQL Service not found."
                        }

                        # Check PostgreSQL Service endpoints.
                        $endpoints = kubectl get endpoints $dbService `
                            -n $namespace `
                            -o jsonpath='{.subsets[*].addresses[*].ip}'

                        if ($LASTEXITCODE -ne 0 -or !$endpoints) {
                            throw "PostgreSQL Service has no ready endpoints."
                        }

                        # Check database Secret.
                        kubectl get secret $secret -n $namespace

                        if ($LASTEXITCODE -ne 0) {
                            throw "Database Secret not found."
                        }

                        # Check required Secret keys without printing values.
                        $secretKeys = kubectl get secret $secret `
                            -n $namespace `
                            -o jsonpath='{.data}'

                        if ($LASTEXITCODE -ne 0) {
                            throw "Could not read database Secret."
                        }

                        if (!$secretKeys.Contains("POSTGRES_USER") -or
                            !$secretKeys.Contains("POSTGRES_PASSWORD")) {
                            throw "Required PostgreSQL Secret keys are missing."
                        }

                        # Check PostgreSQL pod using Service selector.
                        $postgresPods = kubectl get pods `
                            -n $namespace `
                            -l app=postgres `
                            -o jsonpath='{.items[*].metadata.name}'

                        if ($LASTEXITCODE -ne 0 -or !$postgresPods) {
                            throw "PostgreSQL pod not found with label app=postgres."
                        }

                        $postgresPod = ($postgresPods -split '\s+')[0]

                        kubectl wait `
                            --for=condition=Ready `
                            "pod/$postgresPod" `
                            -n $namespace `
                            --timeout=180s

                        if ($LASTEXITCODE -ne 0) {
                            throw "PostgreSQL pod is not ready."
                        }

                        # Create backup directory.
                        $backupDir = Join-Path $env:WORKSPACE "backups"

                        New-Item -ItemType Directory `
                            -Force `
                            -Path $backupDir | Out-Null

                        $backupName = "odoo-$($env:BUILD_NUMBER)-$(Get-Date -Format 'yyyyMMdd-HHmmss').dump"
                        $backupPath = Join-Path $backupDir $backupName

                        Write-Host "Starting PostgreSQL backup..."

                        # Use the PostgreSQL container's environment credentials.
                        $dumpCommand = "PGPASSWORD=`"`$POSTGRES_PASSWORD`" pg_dump -U `"`$POSTGRES_USER`" -d '$dbName' -Fc -f '/tmp/$backupName'"

                        kubectl exec $postgresPod `
                            -n $namespace `
                            -- sh -c $dumpCommand

                        if ($LASTEXITCODE -ne 0) {
                            throw "PostgreSQL backup failed."
                        }

                        # Copy database backup into Jenkins workspace.
                        kubectl cp `
                            "$namespace/$($postgresPod):/tmp/$backupName" `
                            $backupPath

                        if ($LASTEXITCODE -ne 0) {
                            throw "Failed to copy PostgreSQL backup."
                        }

                        Write-Host "Backup saved: $backupPath"

                        # Remove previous Job before creating a new one.
                        kubectl delete job $jobName `
                            -n $namespace `
                            --ignore-not-found=true `
                            --wait=true

                        if ($LASTEXITCODE -ne 0) {
                            throw "Could not delete previous module Job."
                        }

                        # Generate Kubernetes Job YAML.
                        # Do not specify command: this preserves the official Odoo image entrypoint.
                        $jobYaml = @"
apiVersion: batch/v1
kind: Job
metadata:
  name: $jobName
  namespace: $namespace
spec:
  backoffLimit: 0
  activeDeadlineSeconds: 1800
  ttlSecondsAfterFinished: 86400
  template:
    metadata:
      labels:
        app: odoo-module-install
    spec:
      restartPolicy: Never
      containers:
        - name: odoo-module-install
          image: $imageTag
          imagePullPolicy: Always
          args:
            - "-d"
            - "$dbName"
            - "$moduleFlag"
            - "$modules"
            - "--stop-after-init"
            - "--db_host=$dbService"
            - "--db_port=5432"
            - "--db_user=`$(USER)"
            - "--db_password=`$(PASSWORD)"
            - "--addons-path=/mnt/extra-addons,/usr/lib/python3/dist-packages/odoo/addons"
          env:
            - name: HOST
              value: "$dbService"
            - name: PORT
              value: "5432"
            - name: USER
              valueFrom:
                secretKeyRef:
                  name: $secret
                  key: POSTGRES_USER
            - name: PASSWORD
              valueFrom:
                secretKeyRef:
                  name: $secret
                  key: POSTGRES_PASSWORD
"@

                        # Validate generated manifest.
                        if (!$jobYaml.Contains('--db_host=postgres')) {
                            throw "Incorrect PostgreSQL hostname in generated Job."
                        }

                        if (!$jobYaml.Contains('--db_user=$(USER)')) {
                            throw "USER variable was not generated correctly."
                        }

                        if (!$jobYaml.Contains('--db_password=$(PASSWORD)')) {
                            throw "PASSWORD variable was not generated correctly."
                        }

                        $jobFile = Join-Path $env:WORKSPACE "odoo-module-job-generated.yaml"

                        $jobYaml | Set-Content `
                            -Path $jobFile `
                            -Encoding UTF8

                        Write-Host "Generated Job manifest."
                        Write-Host "Image: $imageTag"
                        Write-Host "Database Service: $dbService"
                        Write-Host "Database: $dbName"
                        Write-Host "Modules: $modules"
                        Write-Host "Action: $env:ACTION"

                        # Apply Job.
                        kubectl apply -f $jobFile

                        if ($LASTEXITCODE -ne 0) {
                            throw "Failed to create module installation Job."
                        }

                        # Wait for Job completion.
                        Write-Host "Waiting for Odoo module installation..."

                        kubectl wait `
                            --for=condition=complete `
                            "job/$jobName" `
                            -n $namespace `
                            --timeout=30m

                        $waitExitCode = $LASTEXITCODE

                        # Always display Job logs.
                        kubectl logs `
                            "job/$jobName" `
                            -n $namespace `
                            --all-containers=true

                        if ($waitExitCode -ne 0) {
                            throw "Odoo module installation failed. Review Job logs."
                        }

                        Write-Host "Module installation completed successfully."
                    '''
                }
            }
        }

        stage('Update Odoo Deployment') {
            steps {
                echo 'Updating Odoo Deployment image'

                withCredentials([
                    file(
                        credentialsId: 'kubeconfig-odoo',
                        variable: 'KUBECONFIG_FILE'
                    )
                ]) {
                    powershell '''
                        $env:KUBECONFIG = $env:KUBECONFIG_FILE

                        $namespace = $env:K8S_NAMESPACE
                        $deployment = $env:K8S_DEPLOYMENT
                        $container = $env:K8S_CONTAINER

                        $imageTag = "$env:DOCKER_IMAGE`:$env:BUILD_NUMBER"

                        kubectl set image `
                            "deployment/$deployment" `
                            "$container=$imageTag" `
                            -n $namespace

                        if ($LASTEXITCODE -ne 0) {
                            throw "Failed to update Odoo Deployment."
                        }

                        Write-Host "Odoo image updated to $imageTag"
                    '''
                }
            }
        }

        stage('Deployment Verification') {
            steps {
                echo 'Verifying Odoo rollout'

                withCredentials([
                    file(
                        credentialsId: 'kubeconfig-odoo',
                        variable: 'KUBECONFIG_FILE'
                    )
                ]) {
                    powershell '''
                        $env:KUBECONFIG = $env:KUBECONFIG_FILE

                        $namespace = $env:K8S_NAMESPACE
                        $deployment = $env:K8S_DEPLOYMENT

                        # Verify rollout.
                        kubectl rollout status `
                            "deployment/$deployment" `
                            -n $namespace `
                            --timeout=600s

                        if ($LASTEXITCODE -ne 0) {
                            throw "Odoo rollout failed."
                        }

                        # Display Deployment.
                        kubectl get deployment $deployment -n $namespace

                        # Display Pods.
                        kubectl get pods -n $namespace -o wide

                        # Display deployed image.
                        kubectl get deployment $deployment `
                            -n $namespace `
                            -o jsonpath='{.spec.template.spec.containers[?(@.name=="odoo")].image}'

                        Write-Host ""
                        Write-Host "Deployment verification completed."
                    '''
                }
            }
        }
    }

    post {
        success {
            echo 'Odoo custom-addons deployment completed successfully.'
        }

        failure {
            echo 'Odoo custom-addons deployment failed. Check the failed stage logs.'
        }

        always {
            archiveArtifacts(
                artifacts: 'backups/*,odoo-module-job-generated.yaml',
                allowEmptyArchive: true
            )

            powershell '''
                $docker = $env:DOCKER_EXE

                if (Test-Path $docker) {
                    & $docker logout
                }
            '''

            echo 'Pipeline execution finished.'
        }
    }
}
