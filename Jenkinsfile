```groovy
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

        stage('Validate Modules') {
            steps {
                script {
                    env.MODULES = params.MODULES?.trim()

                    if (!env.MODULES) {
                        error('MODULES parameter is empty.')
                    }

                    echo "Modules selected: ${env.MODULES}"
                    echo "Deployment action: ${params.ACTION}"
                }

                sh './ci/validate-modules.sh'
            }
        }

        stage('Docker Access Check') {
            steps {
                sh '''
                    echo "Checking Docker access..."

                    if ! docker info >/dev/null 2>&1; then
                        echo "ERROR: Jenkins cannot access the Docker daemon."
                        echo "Check Jenkins user membership in the docker group."
                        echo "Run on the Ubuntu host:"
                        echo "sudo usermod -aG docker jenkins"
                        echo "sudo systemctl restart jenkins"
                        exit 1
                    fi

                    docker version
                    echo "Docker access successful."
                '''
            }
        }

        stage('Environment Check') {
            steps {
                sh './ci/check-env.sh'
            }
        }

        stage('Build Docker Image') {
            steps {
                sh './ci/build-image.sh'
            }
        }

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

        stage('Install / Upgrade Modules') {
            steps {
                withCredentials([
                    file(
                        credentialsId: 'kubeconfig-odoo',
                        variable: 'KUBECONFIG'
                    )
                ]) {
                    withEnv(["ACTION=${params.ACTION}"]) {
                        sh './ci/run-module-job.sh'
                    }
                }
            }
        }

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
```
