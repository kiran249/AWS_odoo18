// Release of the Odoo custom modules to UAT.
// Azure DevOps -> Docker image -> Harbor -> backup -> modules -> new Odoo pods

pipeline {
    agent any

    options {
        timestamps()
        disableConcurrentBuilds()
        timeout(time: 5, unit: 'HOURS')
        buildDiscarder(logRotator(numToKeepStr: '50'))
    }

    parameters {
        choice(name: 'ACTION', choices: ['UPGRADE', 'INSTALL', 'ROLLBACK', 'RESTORE'],
            description: 'UPGRADE or INSTALL modules; ROLLBACK to an earlier image; RESTORE a backup')
        string(name: 'MODULES', defaultValue: '',
            description: 'UPGRADE / INSTALL: comma-separated module names')
        string(name: 'DATABASE', defaultValue: 'ifmis-demo-test',
            description: 'Odoo database to work on')
        string(name: 'VERSION', defaultValue: '',
            description: 'ROLLBACK / RESTORE: image version to run, e.g. 18.0.41')
        string(name: 'RESTORE_BACKUP', defaultValue: '',
            description: 'RESTORE: folder name on UAT-BACKUP-01')
    }

    environment {
        // harbor<HOST_SUFFIX>.<DOMAIN> from uat.env / Harbor project / image.
        // Another environment sets ODOO_IMAGE_NAME in Jenkins' global properties.
        IMAGE_NAME = "${env.ODOO_IMAGE_NAME ?: 'harbor-uat.technobraingroup.com/odoo/odoo-uat'}"
        KUBECONFIG = credentials('uat-kubeconfig')
        DB_NAME = "${params.DATABASE.trim()}"
        MODULES = "${params.MODULES.trim()}"
        ACTION = "${params.ACTION}"
        JOB_TIMEOUT_SECONDS = '3600'
    }

    stages {
        stage('Check') {
            steps {
                script {
                    if (!(env.DB_NAME ==~ /[A-Za-z0-9][A-Za-z0-9_.-]*/)) {
                        error "Invalid database name '${env.DB_NAME}'."
                    }
                    def release = params.ACTION in ['UPGRADE', 'INSTALL']
                    // Every image has its own version number, so an earlier one can be run again.
                    env.IMAGE_VERSION = release ? "18.0.${env.BUILD_NUMBER}" : params.VERSION.trim()
                    if (!(env.IMAGE_VERSION ==~ /18\.0\.\d+/)) {
                        error "Set VERSION to an image version such as 18.0.41 (Harbor, or version.txt in the backup)."
                    }
                    env.IMAGE = "${env.IMAGE_NAME}:${env.IMAGE_VERSION}"
                    currentBuild.description = "${params.ACTION} ${env.IMAGE_VERSION} on ${env.DB_NAME}"
                }
                sh './ci/check-env.sh'
            }
        }

        stage('Validate modules') {
            when { expression { params.ACTION in ['UPGRADE', 'INSTALL'] } }
            steps { sh './ci/validate-modules.sh' }
        }

        stage('Build image') {
            when { expression { params.ACTION in ['UPGRADE', 'INSTALL'] } }
            steps { sh './ci/build-image.sh' }
        }

        stage('Push to Harbor') {
            when { expression { params.ACTION in ['UPGRADE', 'INSTALL'] } }
            steps {
                withCredentials([usernamePassword(credentialsId: 'harbor-robot',
                        usernameVariable: 'HARBOR_USER', passwordVariable: 'HARBOR_TOKEN')]) {
                    sh './ci/push-image.sh'
                }
            }
        }

        stage('Backup') {
            steps { sh './ci/backup.sh' }
        }

        stage('Install / upgrade modules') {
            when { expression { params.ACTION in ['UPGRADE', 'INSTALL'] } }
            steps { sh './ci/run-module-job.sh' }
        }

        stage('Restore') {
            when { expression { params.ACTION == 'RESTORE' } }
            environment { RESTORE_BACKUP = "${params.RESTORE_BACKUP.trim()}" }
            steps { sh './ci/restore.sh' }
        }

        stage('Deploy') {
            when { expression { params.ACTION != 'RESTORE' } }
            steps { sh './ci/rollout.sh' }
        }
    }

    post {
        always {
            // The images are in Harbor; keep the disk of the Jenkins server free.
            sh 'docker image rm "$IMAGE" >/dev/null 2>&1 || true; docker image prune -f || true'
        }
    }
}
