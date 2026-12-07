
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
            defaultValue: '',
            description: 'Comma-separated Odoo module names'
        )

        choice(
            name: 'ACTION',
            choices: ['INSTALL', 'UPGRADE'],
            description: 'Choose whether to install or upgrade modules'
        )
    }

    environment {
        GITHUB_REPO = 'https://github.com/kiran249/odoo18-custom-addons.git'
        GITHUB_BRANCH = 'main'

        DOCKER_IMAGE = 'rkiranreddy0296/odoo18-custom-addons'

        K8S_NAMESPACE = 'odoo18'
        K8S_DEPLOYMENT = 'odoo'
        K8S_CONTAINER = 'odoo'
        K8S_JOB = 'odoo-module-install'

        DB_SERVICE = 'postgres'
        DB_NAME = 'test-db'
        DB_SECRET = 'odoo-db-secret'

        JOB_TIMEOUT_SECONDS = '1800'
    }

    stages {

        stage('Checkout') {
            steps {
                checkout([
                    $class: 'GitSCM',
                    branches: [[name: "*/${GITHUB_BRANCH}"]],
                    userRemoteConfigs: [[
                        url: GITHUB_REPO,
                        credentialsId: 'github-credentials'
                    ]]
                ])

                sh 'chmod +x ci/*.sh'
            }
        }

        stage('Validate Modules') {
            steps {
                withEnv([
                    "MODULES=${params.MODULES.trim()}",
                    "ACTION=${params.ACTION}"
                ]) {
                    sh './ci/validate-modules.sh'
                }
            }
        }

        stage('Docker Access Check') {
            steps {
                sh '''
                    echo "Checking Docker access..."

                    docker info >/dev/null 2>&1 || {
                        echo "ERROR: Jenkins cannot access Docker."
                        echo "Add Jenkins user to the Docker group."
                        exit 1
                    }

                    echo "Docker access verified."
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
                        passwordVariable: 'DOCKER_PASSWORD'
                    )
                ]) {
                    sh './ci/push-image.sh'
                }
            }
        }

        stage('Backup Database and Filestore') {
            steps {
                withCredentials([
                    file(
                        credentialsId: 'kubeconfig-odoo',
                        variable: 'KUBECONFIG'
                    )
                ]) {
                    script {
                        env.BACKUP_TIMESTAMP = sh(
                            script: 'date +%Y%m%d-%H%M%S',
                            returnStdout: true
                        ).trim()
                    }

                    sh '''
                        echo "======================================"
                        echo "Starting Odoo Backup"
                        echo "======================================"

                        chmod +x ci/backup-db.sh
                        chmod +x ci/backup-filestore.sh

                        echo "Backup timestamp: ${BACKUP_TIMESTAMP}"

                        echo "Step 1: PostgreSQL Database Backup"
                        ./ci/backup-db.sh

                        echo "Step 2: Odoo Filestore Backup"
                        ./ci/backup-filestore.sh

                        echo "======================================"
                        echo "Database and Filestore Backup Completed"
                        echo "======================================"

                        ls -lh backups/
                    '''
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
                    withEnv([
                        "MODULES=${params.MODULES.trim()}",
                        "ACTION=${params.ACTION}"
                    ]) {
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
            echo """
            ======================================
            ODOO DEPLOYMENT SUCCESSFUL
            ======================================
            Action  : ${params.ACTION}
            Modules : ${params.MODULES}
            Build   : ${BUILD_NUMBER}
            ======================================
            """
        }

        failure {
            echo """
            ======================================
            ODOO DEPLOYMENT FAILED
            ======================================
            Build   : ${BUILD_NUMBER}
            Action  : ${params.ACTION}
            Modules : ${params.MODULES}

            Check Jenkins console output.
            ======================================
            """
        }

        always {
            archiveArtifacts(
                artifacts: 'backups/*,odoo-module-job-generated.yaml',
                allowEmptyArchive: true
            )

            sh '''
                echo "Cleaning Docker resources..."

                docker logout || true
                docker image prune -f || true
            '''
        }
    }
}
