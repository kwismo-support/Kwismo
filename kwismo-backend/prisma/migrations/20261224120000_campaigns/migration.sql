-- AlterTable
ALTER TABLE "Notification" ADD COLUMN "titre" TEXT;
ALTER TABLE "Notification" ADD COLUMN "categorie" TEXT NOT NULL DEFAULT 'system';
ALTER TABLE "Notification" ADD COLUMN "route" TEXT;
ALTER TABLE "Notification" ADD COLUMN "campagneId" TEXT;

-- CreateTable
CREATE TABLE "Campaign" (
    "id" TEXT NOT NULL PRIMARY KEY,
    "titreFr" TEXT NOT NULL,
    "titreEn" TEXT NOT NULL,
    "corpsFr" TEXT NOT NULL,
    "corpsEn" TEXT NOT NULL,
    "categorie" TEXT NOT NULL DEFAULT 'info',
    "route" TEXT,
    "statut" TEXT NOT NULL DEFAULT 'brouillon',
    "declencheur" TEXT NOT NULL DEFAULT 'manuel',
    "dateProgrammee" DATETIME,
    "recurrence" TEXT,
    "heureEnvoi" TEXT,
    "joursSemaine" TEXT,
    "jourDuMois" INTEGER,
    "dateDebut" DATETIME,
    "dateFin" DATETIME,
    "prochainEnvoi" DATETIME,
    "cible" TEXT NOT NULL DEFAULT 'tous',
    "conditions" TEXT,
    "utilisateursCibles" TEXT,
    "canalPush" BOOLEAN NOT NULL DEFAULT true,
    "canalInApp" BOOLEAN NOT NULL DEFAULT true,
    "nbEnvois" INTEGER NOT NULL DEFAULT 0,
    "nbDestinataires" INTEGER NOT NULL DEFAULT 0,
    "dernierEnvoi" DATETIME,
    "creePar" TEXT,
    "createdAt" DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updatedAt" DATETIME NOT NULL
);

-- CreateTable
CREATE TABLE "CampaignDelivery" (
    "id" TEXT NOT NULL PRIMARY KEY,
    "campaignId" TEXT NOT NULL,
    "userId" TEXT NOT NULL,
    "occurrenceKey" TEXT NOT NULL,
    "notificationId" TEXT,
    "pushStatut" TEXT NOT NULL DEFAULT 'non_envoye',
    "dateEnvoi" DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT "CampaignDelivery_campaignId_fkey" FOREIGN KEY ("campaignId") REFERENCES "Campaign" ("id") ON DELETE CASCADE ON UPDATE CASCADE
);

-- CreateTable
CREATE TABLE "PushToken" (
    "id" TEXT NOT NULL PRIMARY KEY,
    "userId" TEXT NOT NULL,
    "token" TEXT NOT NULL,
    "plateforme" TEXT NOT NULL DEFAULT 'android',
    "actif" BOOLEAN NOT NULL DEFAULT true,
    "createdAt" DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updatedAt" DATETIME NOT NULL,
    CONSTRAINT "PushToken_userId_fkey" FOREIGN KEY ("userId") REFERENCES "User" ("id") ON DELETE RESTRICT ON UPDATE CASCADE
);

-- CreateIndex
CREATE INDEX "Notification_campagneId_idx" ON "Notification"("campagneId");
CREATE INDEX "Campaign_statut_idx" ON "Campaign"("statut");
CREATE INDEX "Campaign_prochainEnvoi_idx" ON "Campaign"("prochainEnvoi");
CREATE UNIQUE INDEX "CampaignDelivery_campaignId_userId_occurrenceKey_key" ON "CampaignDelivery"("campaignId", "userId", "occurrenceKey");
CREATE INDEX "CampaignDelivery_campaignId_idx" ON "CampaignDelivery"("campaignId");
CREATE INDEX "CampaignDelivery_userId_idx" ON "CampaignDelivery"("userId");
CREATE UNIQUE INDEX "PushToken_token_key" ON "PushToken"("token");
CREATE INDEX "PushToken_userId_idx" ON "PushToken"("userId");
