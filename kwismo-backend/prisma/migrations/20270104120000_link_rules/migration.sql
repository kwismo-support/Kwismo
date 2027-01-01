CREATE TABLE "LinkRule" (
    "id" TEXT NOT NULL PRIMARY KEY,
    "domain" TEXT NOT NULL,
    "type" TEXT NOT NULL,
    "source" TEXT NOT NULL DEFAULT 'admin',
    "note" TEXT,
    "createdAt" DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX "LinkRule_domain_key" ON "LinkRule"("domain");
CREATE INDEX "LinkRule_type_idx" ON "LinkRule"("type");
