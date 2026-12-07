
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
                        passwordVariable: 'DOCKER_TOKEN'
                    )
                ]) {
                    sh './ci/push-image.sh'
                }
            }
        }

        stage('Backup Database, Filestore and Addons') {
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
                        set -e

                        echo "======================================"
                        echo "Starting Complete Odoo Backup"
                        echo "======================================"

                        echo "Build Number: ${BUILD_NUMBER}"
                        echo "Backup Timestamp: ${BACKUP_TIMESTAMP}"

                        chmod +x ci/backup-db.sh
                        chmod +x ci/backup-filestore.sh
                        chmod +x ci/backup-addons.sh

                        echo ""
                        echo "Step 1: PostgreSQL Database Backup"
                        ./ci/backup-db.sh

                        echo ""
                        echo "Step 2: Odoo Filestore Backup"
                        ./ci/backup-filestore.sh

                        echo ""
                        echo "Step 3: Custom Addons Backup"
                        ./ci/backup-addons.sh

                        echo ""
                        echo "======================================"
                        echo "Complete Odoo Backup Successful"
                        echo "======================================"

                        echo "Generated Backup Files:"
                        ls -lh backups/

                        echo "======================================"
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
