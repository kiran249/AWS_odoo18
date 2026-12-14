
pipeline {
    agent any

    options {
        timestamps()
        disableConcurrentBuilds()
        skipDefaultCheckout(true)
        timeout(time: 60, unit: 'MINUTES')
    }

    parameters {
        choice(
            name: 'DATABASE',
            choices: ['ifmis-demo-test', 'test-db'],
            description: 'Odoo database to install/upgrade modules in, back up, or restore'
        )

        string(
            name: 'OTHER_DATABASE',
            defaultValue: '',
            description: 'Optional: a database not in the list above. When filled in, it is used instead of DATABASE.'
        )

        string(
            name: 'MODULES',
            defaultValue: '',
            description: 'Comma-separated Odoo module names'
        )

        choice(
            name: 'ACTION',
            choices: ['INSTALL', 'UPGRADE', 'RESTORE'],
            description: 'INSTALL or UPGRADE modules, or RESTORE the state saved by an earlier build'
        )

        string(
            name: 'RESTORE_BUILD',
            defaultValue: '',
            description: 'RESTORE only: number of the build to undo. Its backups (taken just before it changed anything) are restored: database, filestore and the image that was running.'
        )

        string(
            name: 'RESTORE_IMAGE',
            defaultValue: '',
            description: 'RESTORE only, optional: image to run instead of the recorded one, e.g. rkiranreddy0296/odoo18-custom-addons:41'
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
        DB_SECRET = 'odoo-db-secret'

        JOB_TIMEOUT_SECONDS = '1800'
    }

    stages {

        stage('Select Database') {
            steps {
                script {
                    def other = (params.OTHER_DATABASE ?: '').trim()
                    def db = other ?: (params.DATABASE ?: '').trim()
                    // Same rule Odoo uses for database names.
                    if (!(db ==~ /[A-Za-z0-9][A-Za-z0-9_.-]*/)) {
                        error "Invalid database name '${db}': use letters, digits, '_', '.' or '-', starting with a letter or digit."
                    }
                    env.DB_NAME = db
                    currentBuild.description = "${params.ACTION} on ${db}"
                    echo "Database: ${db}"
                }
            }
        }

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
            when {
                expression { params.ACTION != 'RESTORE' }
            }
            steps {
                withEnv([
                    "MODULES=${params.MODULES.trim()}",
                    "ACTION=${params.ACTION}"
                ]) {
                    sh './ci/validate-modules.sh'
                }
            }
        }

        stage('Prepare Restore') {
            when {
                expression { params.ACTION == 'RESTORE' }
            }
            steps {
                script {
                    def restoreBuild = params.RESTORE_BUILD.trim()
                    if (!(restoreBuild ==~ /\d+/)) {
                        error "RESTORE_BUILD must be a build number, got '${params.RESTORE_BUILD}'."
                    }
                    if (restoreBuild.toInteger() >= env.BUILD_NUMBER.toInteger()) {
                        error "RESTORE_BUILD must be an earlier build than this one."
                    }
                    // Archived artifacts live under JENKINS_HOME on the controller
                    // (this setup runs builds on the controller itself).
                    def jobPath = env.JOB_NAME.replace('/', '/jobs/')
                    env.RESTORE_SOURCE = "${env.JENKINS_HOME}/jobs/${jobPath}/builds/${restoreBuild}/archive/backups"
                    env.RESTORE_PREFIX = "odoo-${restoreBuild}-"
                }

                sh '''
                    set -eu
                    [ -d "$RESTORE_SOURCE" ] || {
                        echo "ERROR: no archived backups for build $RESTORE_BUILD at $RESTORE_SOURCE"
                        exit 1
                    }
                    rm -rf restore && mkdir -p restore
                    # Only that build's own files (older archives may hold more).
                    find "$RESTORE_SOURCE" -maxdepth 1 -type f -name "${RESTORE_PREFIX}*" -exec cp {} restore/ \\;
                    echo "Backups to restore:"
                    ls -lh restore/
                '''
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
            when {
                expression { params.ACTION != 'RESTORE' }
            }
            steps {
                sh './ci/build-image.sh'
            }
        }

        stage('Push Docker Image') {
            when {
                expression { params.ACTION != 'RESTORE' }
            }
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

                        # The workspace is reused between builds: start empty so this
                        # build archives only its own backups.
                        rm -rf backups && mkdir -p backups

                        chmod +x ci/backup-db.sh
                        chmod +x ci/backup-filestore.sh
                        chmod +x ci/backup-addons.sh

                        # Record which database these backups belong to, so a
                        # RESTORE can refuse to put them into a different one.
                        printf '%s\n' "${DB_NAME}" > "backups/odoo-${BUILD_NUMBER}-${BACKUP_TIMESTAMP}-database.txt"

                        echo ""
                        echo "Step 1: PostgreSQL Database Backup (${DB_NAME})"
                        ./ci/backup-db.sh

                        echo ""
                        echo "Step 2: Odoo Filestore Backup"
                        ./ci/backup-filestore.sh

                        echo ""
                        echo "Step 3: Deployed Image and Custom Addons Backup"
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

        stage('Restore') {
            when {
                expression { params.ACTION == 'RESTORE' }
            }
            steps {
                withCredentials([
                    file(credentialsId: 'kubeconfig-odoo', variable: 'KUBECONFIG'),
                    usernamePassword(
                        credentialsId: 'dockerhub-credentials-new',
                        usernameVariable: 'DOCKER_USER',
                        passwordVariable: 'DOCKER_TOKEN'
                    )
                ]) {
                    withEnv([
                        "RESTORE_DIR=${env.WORKSPACE}/restore",
                        "RESTORE_IMAGE=${params.RESTORE_IMAGE.trim()}"
                    ]) {
                        sh './ci/restore.sh'
                    }
                }
            }
        }

        stage('Install / Upgrade Modules') {
            when {
                expression { params.ACTION != 'RESTORE' }
            }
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
            when {
                expression { params.ACTION != 'RESTORE' }
            }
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
            Database: ${env.DB_NAME}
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
            Database: ${env.DB_NAME}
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
