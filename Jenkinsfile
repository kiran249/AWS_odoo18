// Odoo 18 custom-addons pipeline for a Linux (Ubuntu) Jenkins agent.
//
// Agent requirements:
//   git, docker (jenkins user in the "docker" group), kubectl, python3.
//
// Jenkins credentials:
//   github-credentials         Username/password or token for the repository
//   dockerhub-credentials-new  Username/password (Docker Hub access token)
//   kubeconfig-odoo            Secret file: kubeconfig for the cluster
//
// Jenkins plugins:
//   Pipeline, Git, Credentials Binding, Timestamper.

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
                    // Pass the Jenkins parameter to shell scripts.
                    env.MODULES = params.MODULES?.trim()

                    if (!env.MODULES) {
                        error('MODULES parameter is empty. Please provide Odoo module names.')
                    }

                    echo "Modules selected: ${env.MODULES}"
                    echo "Deployment action: ${params.ACTION}"
                }

                sh './ci/validate-modules.sh'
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
                    sh './ci/run-module-job.sh'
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
