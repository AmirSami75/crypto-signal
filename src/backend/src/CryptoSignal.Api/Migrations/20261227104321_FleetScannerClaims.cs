using System;
using Microsoft.EntityFrameworkCore.Migrations;

#nullable disable

namespace CryptoSignal.Api.Migrations
{
    /// <inheritdoc />
    public partial class FleetScannerClaims : Migration
    {
        /// <inheritdoc />
        protected override void Up(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.CreateTable(
                name: "ScannerSignalClaims",
                columns: table => new
                {
                    Id = table.Column<Guid>(type: "uuid", nullable: false),
                    ScannerSignalId = table.Column<Guid>(type: "uuid", nullable: false),
                    BotId = table.Column<Guid>(type: "uuid", nullable: false),
                    ClaimedAt = table.Column<DateTime>(type: "timestamp with time zone", nullable: false),
                    CreatedAt = table.Column<DateTime>(type: "timestamp with time zone", nullable: false),
                    UpdatedAt = table.Column<DateTime>(type: "timestamp with time zone", nullable: true),
                    IsDeleted = table.Column<bool>(type: "boolean", nullable: false, defaultValue: false),
                    xmin = table.Column<uint>(type: "xid", rowVersion: true, nullable: false),
                    UserCreatedId = table.Column<Guid>(type: "uuid", nullable: true),
                    UserCreatedName = table.Column<string>(type: "text", nullable: true),
                    UserLastUpdatedId = table.Column<Guid>(type: "uuid", nullable: true),
                    UserLastUpdateName = table.Column<string>(type: "text", nullable: true)
                },
                constraints: table =>
                {
                    table.PrimaryKey("PK_ScannerSignalClaims", x => x.Id);
                    table.ForeignKey(
                        name: "FK_ScannerSignalClaims_ScannerSignals_ScannerSignalId",
                        column: x => x.ScannerSignalId,
                        principalTable: "ScannerSignals",
                        principalColumn: "Id",
                        onDelete: ReferentialAction.Restrict);
                    table.ForeignKey(
                        name: "FK_ScannerSignalClaims_TradingBots_BotId",
                        column: x => x.BotId,
                        principalTable: "TradingBots",
                        principalColumn: "Id",
                        onDelete: ReferentialAction.Restrict);
                });

            migrationBuilder.CreateIndex(
                name: "IX_ScannerSignalClaims_Bot_ClaimedAt",
                table: "ScannerSignalClaims",
                columns: new[] { "BotId", "ClaimedAt" });

            migrationBuilder.CreateIndex(
                name: "UX_ScannerSignalClaims_Signal_Bot",
                table: "ScannerSignalClaims",
                columns: new[] { "ScannerSignalId", "BotId" },
                unique: true);
        }

        /// <inheritdoc />
        protected override void Down(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.DropTable(
                name: "ScannerSignalClaims");
        }
    }
}
