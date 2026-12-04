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
            description: 'INSTALL new modules or UPGRADE existing modules'
        )
    }

    environment {
        GITHUB_REPO   = 'https://github.com/kiran249/odoo18-custom-addons.git'
        GITHUB_BRANCH = 'main'

        DOCKER_IMAGE  = 'rkiranreddy0296/odoo18-custom-addons'

        K8S_NAMESPACE  = 'odoo18'
        K8S_DEPLOYMENT = 'odoo'
        K8S_CONTAINER  = 'odoo'
        K8S_JOB        = 'odoo-module-install'

        DB_SERVICE = 'postgres'
        DB_NAME    = 'test-db'
        DB_SECRET  = 'odoo-db-secret'

        JOB_TIMEOUT_SECONDS = '1800'
    }

    stages {

        // -----------------------------------------
        // 1. Checkout
        // -----------------------------------------

        stage('Checkout') {
            steps {
                checkout([
                    $class: 'GitSCM',
                    branches: [[name: "*/${GITHUB_BRANCH}"]],
                    userRemoteConfigs: [[
                        url: "${GITHUB_REPO}",
                        credentialsId: 'github-credentials'
                    ]]
                ])

                sh 'chmod +x ci/*.sh'
            }
        }

        // -----------------------------------------
        // 2. Validate Modules
        // -----------------------------------------

        stage('Validate Modules') {
            steps {
                script {
                    env.MODULES = params.MODULES?.trim()
                    env.ACTION = params.ACTION

                    if (!env.MODULES) {
                        error('MODULES parameter is empty. Please provide module names.')
                    }

                    if (!(env.ACTION in ['INSTALL', 'UPGRADE'])) {
                        error("Invalid deployment action: ${env.ACTION}")
                    }

                    echo "Modules selected: ${env.MODULES}"
                    echo "Deployment action: ${env.ACTION}"
                }

                sh './ci/validate-modules.sh'
            }
        }

        // -----------------------------------------
        // 3. Docker Access Check
        // -----------------------------------------

        stage('Docker Access Check') {
            steps {
                sh '''
                    echo "Checking Docker daemon access..."

                    if ! docker info >/dev/null 2>&1; then
                        echo "ERROR: Jenkins cannot access Docker daemon."
                        echo "Run the following commands on Ubuntu:"
                        echo "sudo usermod -aG docker jenkins"
                        echo "sudo systemctl restart jenkins"
                        exit 1
                    fi

                    docker version

                    echo "Docker daemon connection successful."
                '''
            }
        }

        // -----------------------------------------
        // 4. Environment Check
        // -----------------------------------------

        stage('Environment Check') {
            steps {
                sh './ci/check-env.sh'
            }
        }

        // -----------------------------------------
        // 5. Build Docker Image
        // -----------------------------------------

        stage('Build Docker Image') {
            steps {
                sh './ci/build-image.sh'
            }
        }

        // -----------------------------------------
        // 6. Push Docker Image
        // -----------------------------------------

        stage('Push Docker Image') {
            steps {
                withCredentials([
                    usernamePassword(
                        credentialsId: 'dockerhub-credentials-new',
                        usernameVariable: 'DOCKER_USER',
                        passwordVariable: 'DOCKER_TOKEN'
                    )
                ]) {
                    sh './ci/push-image.sh'
                }
            }
        }

        // -----------------------------------------
        // 7. Backup Database
        // -----------------------------------------

        stage('Backup Database') {
            steps {
                withCredentials([
                    file(
                        credentialsId: 'kubeconfig-odoo',
                        variable: 'KUBECONFIG'
                    )
                ]) {
                    sh './ci/backup-db.sh'
                }
            }
        }

        // -----------------------------------------
        // 8. Install / Upgrade Modules
        // -----------------------------------------

        stage('Install / Upgrade Modules') {
            steps {
                withCredentials([
                    file(
                        credentialsId: 'kubeconfig-odoo',
                        variable: 'KUBECONFIG'
                    )
                ]) {
                    sh './ci/run-module-job.sh'
                }
            }
        }

        // -----------------------------------------
        // 9. Update and Verify Odoo Deployment
        // -----------------------------------------

        stage('Update and Verify Odoo Deployment') {
            steps {
                withCredentials([
                    file(
                        credentialsId: 'kubeconfig-odoo',
                        variable: 'KUBECONFIG'
                    )
                ]) {
                    sh './ci/rollout.sh'
                }
            }
        }
    }

    // -----------------------------------------
    // Post Build Actions
    // -----------------------------------------

    post {

        success {
            echo 'Odoo custom-addons deployment completed successfully.'
        }

        failure {
            echo 'Odoo custom-addons deployment failed. Review the failed stage logs.'
        }

        always {

            archiveArtifacts(
                artifacts: 'backups/*,odoo-module-job-generated.yaml',
                allowEmptyArchive: true
            )

            sh '''
                docker logout >/dev/null 2>&1 || true

                docker image prune -f >/dev/null 2>&1 || true
            '''
        }
    }
}
